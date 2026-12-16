"""Жизнь пати после сбора: статус, счётчик «живём вместе», ачивки, отзывы о соседях и предложения квартир.

- Статус пати: people — ищем соседей, home — собрались, ищем квартиру, living — живём вместе (с даты заезда).
  Статус видят все: пати, которая ищет квартиру, попадает в список для хозяев — они предлагают ей своё жильё.
- Отзыв о соседе пишет только тот, кто прожил с ним хотя бы 2 недели (таблица roommates). Один отзыв на пару,
  его можно переписать. Текст проходит тот же ИИ-фильтр, что и чат.
- Ачивки не хранятся: считаются на лету из того, что уже есть (размер пати, дни вместе, отзывы).
"""
import random
from datetime import date, timedelta
from typing import Literal, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from models import chat_filter
from server import auth, db, roommates
from server.notify import notify, notify_many
from server.routes.social import auto_reply_if_demo, dm_channel
from server.state import engine, listing_by_lid, party_member_ids, party_of, public_user, user_row

router = APIRouter(prefix="/api")

STAGES = {"people": "Ищем соседей", "home": "Ищем квартиру", "living": "Живём вместе"}  # те же фразы, что на сайте
PLUS = ["чистоплотный", "тихий", "платит вовремя", "дружелюбный", "уважает личное пространство", "готовит на всех"]
MINUS = ["шумный", "часто гости", "не убирает за собой", "задерживает оплату"]
SANDBOX = "%@demo.koshuna.kg"


# ---------- ачивки ----------
def _badge(key, title, icon, earned, hint):
    return {"key": key, "title": title, "icon": icon, "earned": bool(earned), "hint": hint}


def party_days(p: dict) -> int | None:
    return roommates.days_between(p["moved_in"], None) if p.get("stage") == "living" and p.get("moved_in") else None


def party_badges(p: dict, size: int, score) -> list[dict]:
    d = party_days(p) or 0
    return [
        _badge("full", "Пати собрана", "users-group", size >= p["size_max"] or p.get("stage") in ("home", "living"),
               "все места заняты"),
        _badge("harmony", "Ладим отлично", "heart", score is not None and score >= 0.8, "совместимость пати 80% и выше"),
        _badge("home", "Нашли квартиру", "home-check", p.get("stage") == "living", "статус «Живём вместе»"),
        _badge("month", "Месяц вместе", "calendar-heart", d >= 30, "30 дней под одной крышей"),
        _badge("half", "Полгода вместе", "flame", d >= 182, "182 дня под одной крышей"),
        _badge("year", "Год вместе", "trophy", d >= 365, "365 дней под одной крышей"),
    ]


def user_badges(u: dict, rv: dict, written: int) -> list[dict]:
    st = roommates.stays(u["id"])
    p = party_of(u["id"])
    return [
        _badge("newcomer", "Новосёл", "key", st, "пожить с кем-то в пати со статусом «Живём вместе»"),
        _badge("good_mate", "Надёжный сосед", "shield-heart", rv["count"] >= 2 and (rv["avg"] or 0) >= 4.5,
               "2 отзыва и средняя оценка от 4,5"),
        _badge("reviewer", "Честный отзыв", "message-star", written, "оставить отзыв соседу"),
        _badge("leader", "Собрал пати", "crown", p and p["leader_id"] == u["id"] and len(party_member_ids(p["id"])) >= 3,
               "быть лидером пати из 3+ человек"),
        _badge("long", "Год под одной крышей", "trophy", any(s["days"] >= 365 for s in st), "прожить с соседями год"),
        _badge("verified", "Проверен", "rosette-discount-check", u.get("verified"), "студенческий проверен модератором"),
    ]


# ---------- статус пати ----------
class StageIn(BaseModel):
    stage: Literal["people", "home", "living"]
    moved_in: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/party/stage")
def set_stage(body: StageIn, user=Depends(auth.current_user)):
    p = party_of(user["id"])
    if not p:
        raise HTTPException(404, "Вы пока не в пати")
    if p["leader_id"] != user["id"]:
        raise HTTPException(403, "Статус меняет лидер пати")
    moved_in = None
    if body.stage == "living":
        if len(party_member_ids(p["id"])) < 2:
            raise HTTPException(409, "Чтобы жить вместе, в пати нужно хотя бы двое")
        try:
            d = date.fromisoformat(body.moved_in or "")
        except ValueError:
            raise HTTPException(422, "Укажите дату заезда")
        if d > date.today() or d < date.today() - timedelta(days=3 * 365):
            raise HTTPException(422, "Дата заезда — не в будущем и не раньше чем 3 года назад")
        moved_in = d.isoformat()
    db.ex("UPDATE parties SET stage = ?, moved_in = ? WHERE id = ?", (body.stage, moved_in, p["id"]))
    p = db.q("SELECT * FROM parties WHERE id = ?", (p["id"],), one=True)
    if body.stage == "living":
        roommates.start_living(p, moved_in)
    else:
        roommates.stop_living(p["id"])
    notify_many(party_member_ids(p["id"]), "party_stage", {"party": p["name"], "stage": STAGES[body.stage]}, "#/party",
                skip=user["id"])
    return {"ok": True}


# ---------- отзывы ----------
def reviews_of(uid: int, viewer: dict) -> dict:
    rows = db.q("SELECT r.*, u.id AS a_id FROM reviews r JOIN users u ON u.id = r.author_id "
                "WHERE r.target_id = ? ORDER BY r.created_at DESC", (uid,))
    items, tags = [], {}
    for r in rows:
        a = user_row(r["a_id"])
        t = [x for x in (r["tags"] or "").split("|") if x]
        for x in t:
            tags[x] = tags.get(x, 0) + 1
        items.append({"rating": r["rating"], "tags": t, "body": r["body"], "created_at": r["created_at"],
                      "author": public_user(a, viewer), "days": roommates.lived_together(r["author_id"], uid),
                      "mine": r["author_id"] == viewer["id"]})
    n = len(items)
    return {"count": n, "avg": round(sum(i["rating"] for i in items) / n, 1) if n else None,
            "tags": sorted(tags.items(), key=lambda kv: (kv[0] in MINUS, -kv[1]))[:6], "items": items}


@router.get("/users/{uid}/story")
def story(uid: int, user=Depends(auth.current_user)):
    """Профиль-история: отзывы соседей, где и сколько жил, ачивки, можно ли мне оставить отзыв."""
    u = user_row(uid)
    if not u:
        raise HTTPException(404, "Пользователь не найден")
    rv = reviews_of(uid, user)
    written = db.q("SELECT COUNT(*) AS n FROM reviews WHERE author_id = ?", (uid,), one=True)["n"]
    days = roommates.lived_together(user["id"], uid) if uid != user["id"] else 0
    counted = roommates.review_days(user["id"], uid) if days else 0
    return {"reviews": rv, "badges": user_badges(u, rv, written), "stays": roommates.stays(uid),
            "lived_with_me": days, "can_review": uid != user["id"] and counted >= roommates.MIN_DAYS,
            "review_opens": roommates.review_opens(user["id"], uid) if days else None,
            "min_days": roommates.MIN_DAYS, "tags": {"plus": PLUS, "minus": MINUS}}


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    tags: list[str] = Field(default_factory=list, max_length=6)
    body: str = Field(default="", max_length=500)

    @field_validator("tags")
    @classmethod
    def known_tags(cls, v):
        return [x for x in dict.fromkeys(v) if x in PLUS + MINUS]


@router.post("/users/{uid}/review")
def write_review(uid: int, body: ReviewIn, user=Depends(auth.current_user)):
    if uid == user["id"]:
        raise HTTPException(400, "О себе отзыв не пишут")
    if not user_row(uid):
        raise HTTPException(404, "Пользователь не найден")
    if roommates.review_days(user["id"], uid) < roommates.MIN_DAYS:
        raise HTTPException(403, f"Отзыв может оставить только тот, кто прожил с человеком хотя бы {roommates.MIN_DAYS} дней")
    text = body.body.strip()
    if text:
        v = chat_filter.classify(engine.chat_model, text)
        if v["hidden"]:
            raise HTTPException(400, "ИИ-фильтр не пропустил текст: похоже на рекламу или мошенничество")
    db.ex("INSERT INTO reviews (author_id, target_id, rating, tags, body) VALUES (?, ?, ?, ?, ?) "
          "ON CONFLICT(author_id, target_id) DO UPDATE SET rating = excluded.rating, tags = excluded.tags, "
          "body = excluded.body, created_at = CURRENT_TIMESTAMP",
          (user["id"], uid, body.rating, "|".join(body.tags), text))
    notify(uid, "review_new", {"who": user["name"]}, f"#/u/{uid}")
    return {"ok": True}


@router.delete("/users/{uid}/review")
def delete_review(uid: int, user=Depends(auth.current_user)):
    db.ex("DELETE FROM reviews WHERE author_id = ? AND target_id = ?", (user["id"], uid))
    return {"ok": True}


# ---------- хозяева предлагают квартиру пати ----------
@router.get("/parties/looking")
def parties_looking(user=Depends(auth.current_user)):
    """Пати, которые собрались и ищут квартиру — их видят хозяева на странице «Сдать жильё»."""
    from server.routes.parties import party_summary
    rows = db.q("SELECT p.* FROM parties p LEFT JOIN users u ON u.id = p.leader_id WHERE p.stage = 'home' "
                "AND (u.email IS NULL OR u.email NOT LIKE ? OR u.id = ?) ORDER BY p.is_demo, p.id DESC",
                (SANDBOX, user["id"]))
    offered = {}
    for r in db.q("SELECT party_id, lid FROM party_listings WHERE added_by = ?", (user["id"],)):
        offered.setdefault(r["party_id"], []).append(r["lid"])
    mine = party_of(user["id"])
    return {"items": [party_summary(p, user) | {"offered": offered.get(p["id"], [])}
                      for p in rows[:40] if not (mine and mine["id"] == p["id"])]}


class OfferIn(BaseModel):
    lid: str = Field(max_length=20)


@router.post("/parties/{pid}/offer")
def offer_home(pid: int, body: OfferIn, user=Depends(auth.current_user)):
    p = db.q("SELECT * FROM parties WHERE id = ?", (pid,), one=True)
    if not p:
        raise HTTPException(404, "Пати не найдена")
    if p.get("stage") != "home":
        raise HTTPException(409, "Эта пати сейчас не ищет квартиру")
    row = db.q("SELECT * FROM listings WHERE id = ? AND owner_id = ?",
               (int(body.lid[1:]) if body.lid[1:].isdigit() else -1, user["id"]), one=True) if body.lid.startswith("u") else None
    if not row or listing_by_lid(body.lid) is None:
        raise HTTPException(403, "Предложить можно только своё объявление")
    if p["leader_id"] == user["id"]:
        raise HTTPException(400, "Это ваша пати")
    db.ex("INSERT INTO party_listings (party_id, lid, added_by) VALUES (?, ?, ?) ON CONFLICT(party_id, lid) DO NOTHING",
          (pid, body.lid, user["id"]))
    if p["leader_id"]:  # пишем лидеру в личку с карточкой квартиры — дальше договариваются в чате
        ch = dm_channel(user["id"], p["leader_id"])
        db.ex("INSERT INTO messages (channel, user_id, body, attach_type, attach_id) VALUES (?, ?, ?, 'listing', ?)",
              (ch, user["id"], f"Здравствуйте! Видел(а), что пати «{p['name']}» ищет квартиру. Могу предложить вот эту — "
                               "она уже в ваших вариантах. Пишите, если интересно посмотреть.", body.lid))
        auto_reply_if_demo(ch, p["leader_id"], user)
    notify_many(party_member_ids(pid), "home_offer", {"who": user["name"], "party": p["name"]}, "#/party/homes")
    return {"ok": True, "channel": dm_channel(user["id"], p["leader_id"]) if p["leader_id"] else None}


# ---------- демо-данные: статусы пати, прошлое соседство и отзывы ----------
PAST_HOMES = ["Квартира у Ошского базара", "Общага на Токтогула", "2к в 12 мкр", "Дом в Джале", "Квартира у ЦУМа",
              "1к в Асанбае", "Квартира на Московской", "3к в Восток-5"]
TEXTS = {
    5: ["Лучший сосед, с которым я жил(а). Всегда договаривались без споров.", "Жили спокойно, по деньгам ни разу не подвёл(а).",
        "Чисто, тихо, по-человечески. Снова бы заселился(ась) вместе."],
    4: ["В целом хорошо, иногда спорили из-за уборки, но решали.", "Нормальный сосед, без сюрпризов.",
        "Хорошо жили, только гости бывали чаще, чем хотелось."],
    3: ["По-разному: режим сна не совпадал, но конфликтов не было.", "Терпимо, но жить снова вместе не стал(а) бы."],
    2: ["Часто шумно и не убирал(а) за собой. Говорили — не помогло."],
    1: ["Задерживал(а) оплату, пришлось разъехаться раньше."],
}


def _demo_review(a: dict, rng: random.Random):
    """Отзыв демо-соседа о демо-человеке a — по его же анкете (чистоплотность, шум, гости)."""
    score = 3.9 + 0.35 * (a["cleanliness"] - 3) - 0.3 * (a["noise"] - 3) - 0.2 * (a["guests"] - 3) + rng.gauss(0, 0.5)
    rating = int(min(5, max(1, round(score))))
    tags = []
    if a["cleanliness"] >= 4: tags.append("чистоплотный")
    if a["noise"] <= 2: tags.append("тихий")
    if a["guests"] >= 4: tags.append("часто гости")
    if a["noise"] >= 4: tags.append("шумный")
    if a["cleanliness"] <= 2: tags.append("не убирает за собой")
    if rating >= 4: tags.append(rng.choice(["платит вовремя", "дружелюбный", "уважает личное пространство", "готовит на всех"]))
    return rating, "|".join(dict.fromkeys(tags)), rng.choice(TEXTS[rating])


def seed_demo_life():
    """Один раз: демо-пати получают статусы, демо-люди — историю соседства и отзывы. Так профили и списки живые."""
    if db.q("SELECT 1 FROM roommates LIMIT 1", one=True):
        return
    rng = random.Random(7)
    today = date.today()
    parties = db.q("SELECT * FROM parties WHERE is_demo = 1 ORDER BY id")
    for i, p in enumerate(parties):
        stage = ["living", "home", "people"][i % 3]
        moved = (today - timedelta(days=rng.randint(12, 420))).isoformat() if stage == "living" else None
        db.ex("UPDATE parties SET stage = ?, moved_in = ? WHERE id = ?", (stage, moved, p["id"]))
        if stage == "living":
            roommates.start_living(db.q("SELECT * FROM parties WHERE id = ?", (p["id"],), one=True), moved)
    # прошлое соседство: демо-люди без пати жили по 2–3 человека в разных квартирах
    people = pd.DataFrame(db.q("SELECT id, gender, cleanliness, noise, guests FROM users WHERE is_demo = 1 "
                               "AND id NOT IN (SELECT user_id FROM party_members)"))
    rows, pairs = [], []
    for g in ("м", "ж"):
        ids = people[people.gender == g].id.tolist()
        rng.shuffle(ids)
        k = 0
        while k + 2 <= min(len(ids), 160):
            size = rng.choice([2, 2, 3])
            grp = ids[k:k + size]
            k += size
            start = today - timedelta(days=rng.randint(200, 900))
            end = start + timedelta(days=rng.randint(40, 330))
            home = rng.choice(PAST_HOMES)
            for a in grp:
                for b in grp:
                    if a != b:
                        rows.append((int(a), int(b), home, start.isoformat(), end.isoformat()))
                        pairs.append((int(a), int(b)))
    db.many("INSERT INTO roommates (user_id, mate_id, party_name, since, until) VALUES (?, ?, ?, ?, ?)", rows)
    by_id = people.set_index("id").to_dict("index")
    reviews = []
    for a, b in pairs:
        if rng.random() < 0.7:   # не все пишут отзывы — как в жизни
            rating, tags, text = _demo_review(by_id[b], rng)
            reviews.append((a, b, rating, tags, text))
    db.many("INSERT INTO reviews (author_id, target_id, rating, tags, body) VALUES (?, ?, ?, ?, ?)", reviews)
