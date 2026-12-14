"""Общее состояние сервера: ML-движок, база и помощники, которые нужны нескольким разделам API."""
import json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from models.pipeline import Engine
from server import db

engine = Engine()
db.init(engine.students)


# ---------- объявления ----------
def _load_user_listings():
    ul = db.df("SELECT * FROM listings")
    if len(ul):
        ul = ul.assign(source="user", lid="u" + ul.id.astype(str), account_age_days=np.nan, photo_ids="",
                       is_fraud=np.nan, is_broker=np.nan)
        scored = engine.score(engine.add_geo(ul))
        engine.listings = pd.concat([engine.listings, scored], ignore_index=True)


_load_user_listings()


def listing_by_lid(lid: str):
    rows = engine.listings[engine.listings.lid == lid]
    return None if rows.empty else rows.iloc[0]


def _clean(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, float) and np.isnan(v):
        return None
    return v


def listing_json(r) -> dict:
    g = (lambda k: _clean(r[k]) if k in r else None)
    return {
        "lid": g("lid"), "kind": g("kind") or "apartment", "source": g("source") or "synthetic",
        "district": g("district"), "lat": g("lat"), "lon": g("lon"), "rooms": int(r["rooms"]), "area": float(r["area"]),
        "floor": g("floor"), "total_floors": g("total_floors"), "renovation": g("renovation"),
        "furnished": bool(g("furnished")), "price": int(r["price"]), "fair_price": int(r["fair_price"]),
        "verdict": r["verdict"], "fraud_risk": round(float(r["fraud_risk"]), 3), "risk_level": r["risk_level"],
        "risk_reasons": r["risk_reasons"], "broker_prob": round(float(r["broker_prob"]), 3),
        "is_broker": bool(r["is_broker_flag"]), "broker_reasons": r["broker_reasons"],
        "description": g("description") or "", "url": g("url"),
    }


# ---------- люди ----------
def user_row(uid: int):
    return db.q("SELECT * FROM users WHERE id = ?", (uid,), one=True)


def friend_ids(uid: int) -> set[int]:
    rows = db.q("SELECT from_id, to_id FROM friends WHERE status = 'accepted' AND (from_id = ? OR to_id = ?)", (uid, uid))
    return {r["to_id"] if r["from_id"] == uid else r["from_id"] for r in rows}


def party_of(uid: int):
    return db.q("SELECT p.* FROM party_members m JOIN parties p ON p.id = m.party_id WHERE m.user_id = ?", (uid,), one=True)


def party_member_ids(pid: int) -> list[int]:
    return [r["user_id"] for r in db.q("SELECT user_id FROM party_members WHERE party_id = ? ORDER BY joined_at, rowid",
                                       (pid,))]


def public_user(u: dict, viewer: dict | None = None, friends: set | None = None) -> dict:
    """Что можно показать другому человеку. Почту и пароль не отдаём никогда.
    Telegram — только друзьям и соседям по пати. Пати и дом — по настройке приватности."""
    me = viewer and viewer["id"] == u["id"]
    if friends is None:
        friends = friend_ids(viewer["id"]) if viewer else set()
    party = party_of(u["id"])
    same_party = bool(viewer and party and party_of(viewer["id"]) and party_of(viewer["id"])["id"] == party["id"])
    is_friend = u["id"] in friends
    show_home = me or same_party or u["privacy_home"] == "all" or (u["privacy_home"] == "friends" and is_friend)
    keys = ["id", "name", "gender", "age", "origin", "university", "district", "occupation", "hobbies", "payment",
            "deposit_ok", "budget", "bedtime", "cleanliness", "smoking", "ok_with_smoking", "guests", "noise",
            "room_share_max", "transport", "zodiac", "about", "verified", "is_demo", "is_moderator"]
    out = {k: _clean(u.get(k)) for k in keys}
    out["languages"] = [x for x in (u.get("languages") or "").split("|") if x]
    out["interests"] = [x for x in (u.get("interests") or "").split("|") if x]
    out["avatar"] = json.loads(u.get("avatar") or "{}")
    out["telegram"] = u.get("telegram") if (me or is_friend or same_party) else None
    out["is_friend"] = is_friend
    out["party"] = ({"id": party["id"], "name": party["name"],
                     "home": listing_json(listing_by_lid(party["chosen_lid"])) if party["chosen_lid"]
                     and listing_by_lid(party["chosen_lid"]) is not None else None}
                    if party and show_home else None)
    if me:
        out.update({k: u.get(k) for k in ["email", "pref_gender", "pref_age_min", "pref_age_max", "privacy_home"]})
    return out


def users_df(where="1=1", args=()) -> pd.DataFrame:
    return db.df(f"SELECT * FROM users WHERE {where}", args)


# ---------- демо-ивенты и сообщения, чтобы разделы не были пустыми ----------
def _seed_social():
    if db.q("SELECT COUNT(*) AS n FROM events", one=True)["n"]:
        return
    demo = db.q("SELECT id, university, district FROM users WHERE is_demo = 1 LIMIT 40")
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    events = [
        ("global", "Знакомство первокурсников koshuna", "Кофе, настолки, найдём соседей", "кофе", 2, "Кофейня в ЦУМе", 42.8766, 74.6143, 30),
        ("uni", "Футбол 5×5 после пар", "Нужны ещё 4 человека", "футбол", 1, "Стадион Спартак", 42.8682, 74.6066, 10),
        ("nearby", "Пробежка по Ботаническому саду", "Лёгкий темп, 5 км", "спорт", 3, "Ботанический сад", 42.8462, 74.5841, 15),
        ("global", "Поход в Ала-Арчу", "Выезд в 8:00, берите воду", "походы", 5, "Площадь Ала-Тоо (сбор)", 42.8765, 74.6036, 20),
        ("uni", "Учим анатомию вместе", "Готовимся к коллоквиуму", "медицина", 2, "Библиотека КГМА", 42.8420, 74.6075, 12),
        ("nearby", "Настолки у Филармонии", "Мафия и Codenames", "игры", 4, "Антикафе у Филармонии", 42.8750, 74.5930, 12),
        ("global", "International students meetup", "English speaking club", "музыка", 6, "Dubovy Park", 42.8780, 74.6110, 25),
    ]
    for i, (scope, title, desc, cat, days, place, lat, lon, cap) in enumerate(events):
        creator = demo[i]
        eid = db.ex("INSERT INTO events (scope, university, district, title, description, category, starts_at, place, "
                    "lat, lon, capacity, creator_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (scope, creator["university"], creator["district"], title, desc, cat,
                     (now + timedelta(days=days, hours=2)).isoformat(timespec="minutes"), place, lat, lon, cap,
                     creator["id"]))
        for d in demo[i + 1: i + 1 + (i % 4) + 2]:
            db.ex("INSERT INTO event_going (event_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING", (eid, d["id"]))
    for uid, text in [(demo[0]["id"], "Всем привет! Кто ищет соседей рядом с Джалом?"),
                      (demo[1]["id"], "Hi! Anyone from India looking for a flat near КГМА?"),
                      (demo[2]["id"], "Салам! Футбол в субботу кимдер барат?"),
                      (demo[3]["id"], "Совет: никогда не переводите предоплату без просмотра квартиры")]:
        db.ex("INSERT INTO messages (channel, user_id, body) VALUES ('global', ?, ?)", (uid, text))


_seed_social()
