"""Демо-вход для жюри: один клик — и ты студент с готовой пати.

Каждый клик создаёт свою «песочницу»: новый аккаунт (почта demo-…@demo.koshuna.kg, без пароля — войти в него
можно только этой кнопкой), пати на троих с двумя демо-соседями, заявку в пати, сообщения в чате пати и в личке.
Песочницы разных людей не мешают друг другу. Песочницы старше 12 часов удаляются при следующем клике.
"""
import json
import random
import secrets
from datetime import datetime, timedelta, timezone

import pandas as pd
from fastapi import APIRouter, Request, Response

from models import chat_filter
from server import auth, db
from server.notify import notify
from server.routes.accounts import compat_with
from server.state import drop_user_listings, engine, users_df

router = APIRouter(prefix="/api")

DEMO_DOMAIN = "@demo.koshuna.kg"
NAMES = {"м": ["Нурлан", "Бакыт", "Эрлан", "Данияр", "Азамат"], "ж": ["Айпери", "Алина", "Жибек", "Мээрим", "Сезим"]}


def _cleanup():
    """Удаляем старые песочницы и пати, в которых не осталось живых людей."""
    old = (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y-%m-%d %H:%M:%S")
    for u in db.q("SELECT id FROM users WHERE email LIKE ? AND created_at < ?", (f"%{DEMO_DOMAIN}", old)):
        db.ex("DELETE FROM parties WHERE leader_id = ?", (u["id"],))
        drop_user_listings(u["id"])
        db.ex("DELETE FROM users WHERE id = ?", (u["id"],))
    db.ex("DELETE FROM parties WHERE is_demo = 0 AND id NOT IN "
          "(SELECT m.party_id FROM party_members m JOIN users u ON u.id = m.user_id WHERE u.is_demo = 0)")


@router.post("/auth/demo")
def demo_login(request: Request, response: Response):
    _cleanup()
    free = users_df("is_demo = 1 AND is_banned = 0 AND id NOT IN (SELECT user_id FROM party_members)")
    uni = free.university.value_counts().index[0]          # вуз, где больше всего свободных людей
    pool = free[free.university == uni]
    # профиль песочницы: берём настоящую анкету демо-студента как основу и даём новое имя и аватар
    base = pool.sample(1, random_state=random.randrange(10 ** 6)).iloc[0].to_dict()
    rnd = random.Random()
    row = {c: base.get(c) for c in db.USER_FIELDS}
    row.update(name=rnd.choice(NAMES[row["gender"] if row["gender"] in NAMES else "м"]), about="Демо-аккаунт для знакомства с koshuna", telegram="", privacy_home="all",
               pref_gender="any", pref_age_min=None, pref_age_max=None, zodiac="",
               avatar=json.dumps({"skin": rnd.randrange(5), "hair": rnd.randrange(7), "hairColor": rnd.choice([0, 1, 2, 3, 5]),
                                  "eyes": rnd.randrange(4), "mouth": rnd.choice([0, 1]), "acc": rnd.randrange(5),
                                  "bg": rnd.randrange(6)}))
    row = {k: (None if isinstance(v, float) and v != v else (v.item() if hasattr(v, "item") else v)) for k, v in row.items()}
    email = f"demo-{secrets.token_hex(6)}{DEMO_DOMAIN}"
    cols = db.USER_FIELDS
    uid = db.ex(f"INSERT INTO users (email, password_hash, {', '.join(cols)}) VALUES (?, NULL, {', '.join('?' * len(cols))})",
                (email, *[row[c] for c in cols]))
    me = db.q("SELECT * FROM users WHERE id = ?", (uid,), one=True)

    # соседи: самый совместимый и средний — чтобы в лобби было видно и сильную пару, и слабое звено
    others = compat_with(me, pool[pool.id != base["id"]]).sort_values("compatibility", ascending=False)
    others = others[others["name"] != me["name"]].drop_duplicates("name")  # в демо-пати не должно быть двух «Sana»
    best = others.iloc[0]
    # третий сосед: хорошо подходит мне, но с «лучшим» у него слабее — в лобби будет видно слабое звено (~60–75%)
    rest = others.iloc[1:41]
    rest = rest[rest["name"] != best["name"]]
    with_best = compat_with(others.loc[[best.name]].iloc[0].to_dict(), rest).compatibility
    weak = pd.concat([rest.compatibility, with_best], axis=1).min(axis=1)
    mid = rest.loc[(weak - 0.68).abs().idxmin()]
    asker = rest[(rest.index != mid.name) & (rest["name"] != best["name"]) & (rest["name"] != mid["name"])].iloc[0]
    pid = db.ex("INSERT INTO parties (name, description, leader_id, size_max, budget_pp, university, district, is_open) "
                "VALUES (?, ?, ?, 4, ?, ?, ?, 1)",
                ("Ала-Тоо Squad", "Ищем ещё одного тихого соседа рядом с вузом", uid, int(me["budget"]), uni, me["district"]))
    for m in (uid, int(best.id), int(mid.id)):
        db.ex("INSERT INTO party_members (party_id, user_id) VALUES (?, ?)", (pid, m))
    db.ex("INSERT INTO party_invites (party_id, user_id, kind, from_id) VALUES (?, ?, 'request', ?)",
          (pid, int(asker.id), int(asker.id)))

    channel = f"party:{pid}"
    for who, text in ((best, f"Привет, {me['name']}! Рад, что собрались. Давай смотреть квартиры рядом с вузом"),
                      (mid, "Я за! Только чтобы до 15 тысяч на человека и без посредников"),
                      (best, "ИИ показывает, что у нас с тобой совместимость высокая, а режим сна у {x} другой — обсудим".format(x=mid["name"]))):
        db.ex("INSERT INTO messages (channel, user_id, body) VALUES (?, ?, ?)", (channel, int(who.id), text))
    db.ex("INSERT INTO friends (from_id, to_id, status) VALUES (?, ?, 'accepted')", (int(best.id), uid))
    a, b = sorted((uid, int(best.id)))
    db.ex("INSERT INTO messages (channel, user_id, body) VALUES (?, ?, ?)",
          (f"dm:{a}:{b}", int(best.id), "Кстати, глянь вкладку «Жильё для пати» — там ИИ подобрал варианты на троих"))

    # «хозяин» пишет в личку типичную схему — её скрывает настоящий ИИ-фильтр чата (так в демо виден фильтр)
    host = rest.drop([mid.name, asker.name]).iloc[0]
    scam = "Квартира 2к у Ала-Тоо за 9000, срочно! Нужна предоплата 5000 на карту, без просмотра, пишите в ватсап"
    verdict = chat_filter.classify(engine.chat_model, scam)
    h1, h2 = sorted((uid, int(host.id)))
    db.ex("INSERT INTO messages (channel, user_id, body, flag, flag_score, hidden) VALUES (?, ?, ?, ?, ?, ?)",
          (f"dm:{h1}:{h2}", int(host.id), scam, None if verdict["label"] == "ok" else verdict["label"], verdict["score"],
           int(verdict["hidden"])))

    # прошлое соседство: полгода жили с демо-человеком — он уже оставил отзыв, а ты можешь ответить своим
    past_pool = rest.drop([mid.name, asker.name, host.name])
    same = past_pool[past_pool.gender == me["gender"]]
    ex_mate = (same if len(same) else past_pool).iloc[0]
    start = (datetime.now(timezone.utc) - timedelta(days=260)).date().isoformat()
    end = (datetime.now(timezone.utc) - timedelta(days=75)).date().isoformat()
    for x, y in ((uid, int(ex_mate.id)), (int(ex_mate.id), uid)):
        db.ex("INSERT INTO roommates (user_id, mate_id, party_name, since, until) VALUES (?, ?, ?, ?, ?)",
              (x, y, "Квартира у Ошского базара", start, end))
    db.ex("INSERT INTO reviews (author_id, target_id, rating, tags, body) VALUES (?, ?, 5, ?, ?)",
          (int(ex_mate.id), uid, "чистоплотный|платит вовремя|дружелюбный",
           "Полгода жили вместе у Ошского базара — ни одного спора из-за денег или уборки. Рекомендую!"))
    notify(uid, "review_new", {"who": ex_mate["name"]}, f"#/u/{uid}")

    # уведомления, чтобы колокольчик сразу показал, как это работает
    notify(uid, "party_request", {"party": "Ала-Тоо Squad", "who": asker["name"]}, "#/party")
    notify(uid, "message", {"who": best["name"], "chat": "Ала-Тоо Squad"}, f"#/chat/party%3A{pid}")
    notify(uid, "message", {"who": best["name"], "chat": best["name"]}, f"#/chat/dm%3A{a}%3A{b}")

    auth.start_session(request, response, uid)
    return {"id": uid}
