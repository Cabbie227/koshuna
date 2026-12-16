"""Общее состояние сервера: ML-движок, база и помощники, которые нужны нескольким разделам API."""
import json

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


def drop_user_listings(uid: int):
    """Объявления хозяина уходят вместе с ним (удалил аккаунт или истекла демо-песочница)."""
    lids = {f"u{r['id']}" for r in db.q("SELECT id FROM listings WHERE owner_id = ?", (uid,))}
    if lids:
        db.ex("DELETE FROM listings WHERE owner_id = ?", (uid,))
        engine.listings = engine.listings[~engine.listings.lid.isin(lids)].reset_index(drop=True)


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
        "price_by_rule": bool(g("price_by_rule")),
        "verdict": r["verdict"], "fraud_risk": round(float(r["fraud_risk"]), 3), "risk_level": r["risk_level"],
        "risk_reasons": r["risk_reasons"], "broker_prob": round(float(r["broker_prob"]), 3),
        "is_broker": bool(r["is_broker_flag"]), "broker_reasons": r["broker_reasons"],
        "description": g("description") or "", "url": g("url"),
        # только у объявлений, добавленных людьми на koshuna
        "address": g("address") or "", "max_people": g("max_people"), "utilities": bool(g("utilities")),
        "deposit": g("deposit"), "owner_id": g("owner_id"), "created_at": g("created_at"),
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
