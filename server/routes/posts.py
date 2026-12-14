"""Лента «Ищу соседей»: короткие запросы вместо бесконечного общего чата.

Каждый человек держит в ленте один запрос (новый заменяет старый), запрос живёт 14 дней.
Лидер может написать от имени пати: тогда к запросу прикрепляется пати со свободными местами.
Текст проверяет тот же ИИ-фильтр, что и чат: мошенничество, рекламу и увод в мессенджеры другие не увидят.
Рядом с каждым запросом — совместимость автора с тобой, посчитанная моделью соседей.
"""
import random
from datetime import datetime, timedelta, timezone

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException

from models import chat_filter
from models import party as party_ai
from server import auth, db
from server.routes.accounts import compat_with
from server.routes.parties import _members_df, party_summary
from server.schemas import PostIn
from server.state import engine, party_of, public_user, users_df

router = APIRouter(prefix="/api")
TTL_DAYS = 14
DEMO_SHOWN = 8
SANDBOX = "%@demo.koshuna.kg"


def _since(days=TTL_DAYS) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def _party_card(party_id, viewer):
    p = db.q("SELECT * FROM parties WHERE id = ?", (party_id,), one=True) if party_id else None
    if not p:
        return None
    s = party_summary(p, viewer)
    return s if s["is_open"] and s["size"] < s["size_max"] else None  # места кончились — карточку пати не показываем


@router.get("/posts")
def feed(scope: str = "all", user=Depends(auth.current_user)):
    where = ["p.created_at >= ?", "u.is_banned = 0",
             "(p.hidden = 0 OR p.user_id = ?)",                              # скрытое ИИ видит только автор
             "(u.email IS NULL OR u.email NOT LIKE ? OR p.user_id = ?)"]     # песочницы демо-входа не светим другим
    args = [_since(), user["id"], SANDBOX, user["id"]]
    if scope == "uni":
        where.append("u.university = ?")
        args.append(user["university"])
    base = f"SELECT p.*, u.is_demo AS author_demo FROM posts p JOIN users u ON u.id = p.user_id WHERE {' AND '.join(where)}"
    rows = (db.q(base + " AND u.is_demo = 0 ORDER BY p.created_at DESC LIMIT 60", tuple(args))
            + db.q(base + " AND u.is_demo = 1", tuple(args)))  # демо-примеров много: ниже выберем самые подходящие
    if not rows:
        return {"items": []}
    authors = users_df(f"id IN ({','.join('?' * len(rows))})", tuple(r["user_id"] for r in rows))
    others = authors[authors.id != user["id"]]
    comp = compat_with(user, others).set_index("id") if len(others) else pd.DataFrame()
    by_id = {int(a["id"]): a for a in authors.to_dict("records")}
    score = lambda r: None if r["user_id"] not in comp.index else float(comp.loc[r["user_id"]].compatibility)
    me_df = pd.DataFrame([user])

    def party_fit(pid):  # какой станет совместимость пати, если я вступлю
        fit = party_ai.suggest(engine.match_model, _members_df(pid), me_df, k=1)
        return None if fit.empty else round(float(fit.new_score.iloc[0]), 3)

    # примеры от демо-профилей: только те, с кем человек в принципе может жить, и самые совместимые.
    # «Ищу соседку» видят девушки, «ищу соседа» — парни; пати со свободным местом — все, кого пускают фильтры.
    def fits(r):
        a = by_id.get(r["user_id"])
        party = r["party_id"] and db.q("SELECT gender FROM parties WHERE id = ?", (r["party_id"],), one=True)
        if party and (party["gender"] or "any") not in ("any", user["gender"]):
            return False
        return (a is not None and (r["party_id"] or a["gender"] == user["gender"])
                and party_ai.allowed_with(user, a) and party_ai.allowed_with(a, user))
    demo = sorted((r for r in rows if r["author_demo"] and fits(r)), key=lambda r: -(score(r) or 0))
    picked, names, n_party = [], set(), 0
    for r in demo:  # до 2 пати со свободным местом + самые совместимые люди; имена у демо повторяются
        name = by_id[r["user_id"]]["name"]
        if name in names or (r["party_id"] and (n_party >= 2 or not _party_card(r["party_id"], user)
                                                or (party_fit(r["party_id"]) or 0) < 0.5)):   # пример — только подходящая пати
            continue
        if not r["party_id"] and len(picked) - n_party >= DEMO_SHOWN - 2:
            continue
        names.add(name)
        picked.append(r)
        n_party += bool(r["party_id"])
    picked.sort(key=lambda r: r["created_at"], reverse=True)

    my_party = party_of(user["id"])
    out = []
    for r in [r for r in rows if not r["author_demo"]] + picked:
        a = by_id.get(r["user_id"])
        if a is None:
            continue
        mine = r["user_id"] == user["id"]
        c = None if mine or r["user_id"] not in comp.index else comp.loc[r["user_id"]]
        card = _party_card(r["party_id"], user)
        in_it = bool(my_party and r["party_id"] == my_party["id"])
        out.append({"id": r["id"], "body": r["body"], "created_at": r["created_at"], "mine": mine,
                    "hidden": bool(r["hidden"]), "flag": r["flag"],
                    "author": public_user(a, user),
                    "compatibility": (party_fit(card["id"]) if card and not in_it and not mine
                                      else None if c is None else round(float(c.compatibility), 3)),
                    "compat_kind": "party" if card and not in_it and not mine else "person",
                    "why": None if c is None or card else c.why,
                    "party": card, "in_my_party": in_it})
    return {"items": out}


@router.post("/posts")
def add_post(body: PostIn, user=Depends(auth.current_user)):
    text = body.body.strip()
    party_id = None
    if body.as_party:
        p = party_of(user["id"])
        if not p or p["leader_id"] != user["id"]:
            raise HTTPException(403, "Писать от имени пати может только её лидер")
        party_id = p["id"]
    v = chat_filter.classify(engine.chat_model, text)
    db.ex("DELETE FROM posts WHERE user_id = ?", (user["id"],))  # один живой запрос на человека — без спама
    pid = db.ex("INSERT INTO posts (user_id, party_id, body, flag, flag_score, hidden) VALUES (?, ?, ?, ?, ?, ?)",
                (user["id"], party_id, text, None if v["label"] == "ok" else v["label"], v["score"], int(v["hidden"])))
    return {"id": pid, "hidden": v["hidden"], "flag": None if v["label"] == "ok" else v["label"]}


@router.delete("/posts/{pid}")
def delete_post(pid: int, user=Depends(auth.current_user)):
    p = db.q("SELECT user_id FROM posts WHERE id = ?", (pid,), one=True)
    if not p:
        raise HTTPException(404, "Запрос не найден")
    if p["user_id"] != user["id"] and not user["is_moderator"]:
        raise HTTPException(403, "Это чужой запрос")
    db.ex("DELETE FROM posts WHERE id = ?", (pid,))
    return {"ok": True}


# ---------- примеры от демо-профилей, чтобы лента не была пустой на защите ----------
def _demo_text(u, rng):
    """Запрос «как написал бы человек» из его анкеты: 2–3 факта в случайном порядке."""
    she = u["gender"] == "ж"
    uni = u["university"].split(" (")[0]
    budget = f"{int(u['budget']):,}".replace(",", " ")
    h = int(u["bedtime"])
    sleep = ("жаворонок, ложусь до 22" if h <= 22 else "ложусь около 23" if h == 23
             else "ложусь около полуночи" if h == 24 else "сова, ложусь поздно")
    interests = [x for x in str(u.get("interests") or "").split("|") if x][:2]
    facts = [
        ("Не курю" if not u["smoking"] else "Курю, но только на улице") + f", {sleep}.",
        "Люблю порядок, уборка по графику." if u["cleanliness"] >= 4 else
        "За собой убираю, без фанатизма." if u["cleanliness"] <= 2 else "Чистота — да, график — можно.",
        "Гости у меня редко." if u["guests"] <= 2 else "Иногда приходят друзья, заранее предупреждаю." if u["guests"] >= 4 else "",
        f"Из интересов: {', '.join(interests)}." if interests else "",
        rng.choice(["Готова заехать с февраля." if she else "Готов заехать с февраля.",
                    "Можно вместе смотреть квартиры на выходных.", "Хочу без посредников, напрямую от хозяина.",
                    "Есть пара вариантов на примете, нужен человек в долю.", "Готовлю на всех, если что :)",
                    "Ищу надолго, минимум до лета."]),
    ]
    facts = [f for f in facts if f]
    rng.shuffle(facts)
    near = f"поближе к вузу ({uni})"       # без склонений: названия вузов в родительном падеже ломаются
    head = rng.choice([f"Ищу {'соседку' if she else 'соседа'} {near}, до {budget} сом на человека.",
                       f"Ищу {'соседку' if she else 'соседа'} в квартиру {near}, бюджет до {budget} сом.",
                       f"{'Нужна соседка' if she else 'Нужен сосед'} для съёма {near}. Могу до {budget} сом в месяц."])
    return " ".join([head] + facts[:3])


def seed_demo_posts(n=400):
    """Свежие примеры: если демо-запросов за последние 10 дней мало, добавляем новых (с разной «давностью»)."""
    have = db.q("SELECT COUNT(*) AS n FROM posts p JOIN users u ON u.id = p.user_id WHERE u.is_demo = 1 AND p.created_at >= ?",
                (_since(10),), one=True)["n"]
    if have >= n // 2:
        return
    rng = random.Random()
    pool = users_df("is_demo = 1 AND is_banned = 0")
    if pool.empty:
        return
    db.ex("DELETE FROM posts WHERE user_id IN (SELECT id FROM users WHERE is_demo = 1)")
    now = datetime.now(timezone.utc)
    leaders = db.q("SELECT p.id, p.leader_id, p.size_max, p.name FROM parties p WHERE p.is_demo = 1 AND p.is_open = 1")
    for p in leaders[:3]:
        size = db.q("SELECT COUNT(*) AS n FROM party_members WHERE party_id = ?", (p["id"],), one=True)["n"]
        if size >= p["size_max"]:
            continue
        free = p["size_max"] - size
        text = (f"В пати «{p['name']}» свободно {free} {'место' if free == 1 else 'места'}. "
                f"Ищем спокойного человека без вредных привычек, квартиру выбираем вместе.")
        ts = (now - timedelta(hours=rng.randint(2, 120))).strftime("%Y-%m-%d %H:%M:%S")
        db.ex("INSERT INTO posts (user_id, party_id, body, created_at) VALUES (?, ?, ?, ?)", (p["leader_id"], p["id"], text, ts))
    for u in pool.sample(min(n, len(pool)), random_state=rng.randint(0, 10**6)).to_dict("records"):
        if party_of(u["id"]):
            continue
        ts = (now - timedelta(hours=rng.randint(1, 200))).strftime("%Y-%m-%d %H:%M:%S")
        db.ex("INSERT INTO posts (user_id, body, created_at) VALUES (?, ?, ?)", (u["id"], _demo_text(u, rng), ts))
