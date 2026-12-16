"""Пати: создание, лобби, приглашения и заявки, ИИ-совместимость, жильё для пати и голосование."""
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException

from models import party as party_ai
from server import auth, db, roommates
from server.routes import life
from server.notify import notify, notify_many
from server.schemas import LidIn, PartyIn, UserRef, VoteIn
from server.state import (engine, friend_ids, listing_by_lid, listing_json, party_member_ids, party_of, public_user,
                          users_df)

router = APIRouter(prefix="/api")


def _members_df(pid: int) -> pd.DataFrame:
    ids = party_member_ids(pid)
    df = users_df(f"id IN ({','.join('?' * len(ids))})", tuple(ids)) if ids else users_df("0")
    return df.set_index("id", drop=False).loc[ids].reset_index(drop=True) if ids else df


def _my_party(user) -> dict:
    p = party_of(user["id"])
    if not p:
        raise HTTPException(404, "Сначала создай пати или вступи в неё — это во вкладке «Пати»")
    return p


def _leader_only(p, user):
    if p["leader_id"] != user["id"]:
        raise HTTPException(403, "Это может только лидер пати")


def _join(pid: int, uid: int):
    p = db.q("SELECT * FROM parties WHERE id = ?", (pid,), one=True)
    if len(party_member_ids(pid)) >= p["size_max"]:
        raise HTTPException(409, "В пати нет мест")
    if party_of(uid):
        raise HTTPException(409, "Человек уже в другой пати")
    db.ex("INSERT INTO party_members (party_id, user_id) VALUES (?, ?)", (pid, uid))
    roommates.joined(pid, uid)
    # остальные приглашения и заявки этого человека больше не нужны
    db.ex("UPDATE party_invites SET status = 'cancelled' WHERE user_id = ? AND status = 'pending'", (uid,))


def gender_ok(p: dict, u: dict) -> bool:
    """Пати «только девушки» / «только парни» — чужой пол туда не зовут и не пускают."""
    return (p.get("gender") or "any") in ("any", u["gender"])


GENDER_ERR = {"ж": "Эта пати только для девушек", "м": "Эта пати только для парней"}


def party_summary(p: dict, viewer=None) -> dict:
    members = _members_df(p["id"])
    compat = party_ai.party_compat(engine.match_model, members) if len(members) >= 2 else {"score": None}
    return {"id": p["id"], "name": p["name"], "description": p["description"], "size_max": p["size_max"],
            "size": len(members), "budget_pp": p["budget_pp"], "university": p["university"],
            "district": p["district"], "is_open": bool(p["is_open"]), "is_demo": bool(p["is_demo"]),
            "gender": p.get("gender") or "any",
            "leader_id": p["leader_id"], "compat": compat.get("score"),
            "stage": p.get("stage") or "people", "moved_in": p.get("moved_in"), "days_together": life.party_days(p),
            "reviews_open": roommates.party_reviews_open(p["id"]) if p.get("stage") == "living" else False,
            "badges": life.party_badges(p, len(members), compat.get("score")),
            "members": [{"id": int(r["id"]), "name": r["name"], "avatar": public_user(r, viewer)["avatar"]}
                        for r in members.to_dict("records")]}


# ---------- список и создание ----------
@router.get("/parties")
def list_parties(scope: str = "open", stage: str = "people", user=Depends(auth.current_user)):
    """Открытые пати + насколько я впишусь в каждую (совместимость пати, если бы я вступил)."""
    # пати из песочниц демо-входа (лидер с почтой @demo.koshuna.kg) видит только их владелец
    # «ищут соседей» — открытые пати со свободными местами; «ищут квартиру» и «живут вместе» видны всем
    rows = db.q("SELECT p.* FROM parties p LEFT JOIN users u ON u.id = p.leader_id WHERE COALESCE(p.stage, 'people') = ? "
                + ("AND p.is_open = 1 " if stage == "people" else "")
                + "AND (u.email IS NULL OR u.email NOT LIKE '%@demo.koshuna.kg' OR u.id = ?) ORDER BY p.is_demo, p.created_at DESC",
                (stage, user["id"]))
    if scope == "uni":
        rows = [r for r in rows if r["university"] == user["university"]]
    rows = [r for r in rows if gender_ok(r, user)]
    me_df = pd.DataFrame([user])
    out = []
    for p in rows[:60]:
        s = party_summary(p, user)
        if stage == "people" and s["size"] >= s["size_max"]:
            continue
        members = _members_df(p["id"])
        fit = party_ai.suggest(engine.match_model, members, me_df, k=1)
        s["my_fit"] = None if fit.empty else round(float(fit.new_score.iloc[0]), 3)
        out.append(s)
    out.sort(key=lambda s: (s["is_demo"], -(s["my_fit"] or 0)))
    return {"items": out}


@router.post("/parties")
def create_party(body: PartyIn, user=Depends(auth.current_user)):
    if party_of(user["id"]):
        raise HTTPException(409, "Вы уже в пати — сначала выйдите из неё")
    if not gender_ok(body.model_dump(), user):
        raise HTTPException(400, "Пол пати не совпадает с вашим")
    pid = db.ex("INSERT INTO parties (name, description, leader_id, size_max, budget_pp, university, district, is_open, gender) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (body.name, body.description, user["id"], body.size_max, body.budget_pp or user["budget"],
                 body.university or user["university"], body.district or user["district"], int(body.is_open), body.gender))
    _join(pid, user["id"])
    return {"id": pid}


@router.put("/parties/mine")
def edit_party(body: PartyIn, user=Depends(auth.current_user)):
    p = _my_party(user)
    _leader_only(p, user)
    if body.size_max < len(party_member_ids(p["id"])):
        raise HTTPException(409, "Размер меньше, чем людей в пати")
    if body.gender != "any" and not _members_df(p["id"]).gender.eq(body.gender).all():
        raise HTTPException(409, "В пати уже есть люди другого пола")
    db.ex("UPDATE parties SET name=?, description=?, size_max=?, budget_pp=?, university=?, district=?, is_open=?, gender=? "
          "WHERE id=?", (body.name, body.description, body.size_max, body.budget_pp, body.university, body.district,
                         int(body.is_open), body.gender, p["id"]))
    return {"ok": True}


@router.get("/parties/{pid}")
def get_party(pid: int, user=Depends(auth.current_user)):
    p = db.q("SELECT * FROM parties WHERE id = ?", (pid,), one=True)
    if not p:
        raise HTTPException(404, "Пати не найдена")
    s = party_summary(p, user)
    fit = party_ai.suggest(engine.match_model, _members_df(pid), pd.DataFrame([user]), k=1)
    s["my_fit"] = None if fit.empty else round(float(fit.new_score.iloc[0]), 3)
    s["my_request"] = bool(db.q("SELECT 1 FROM party_invites WHERE party_id=? AND user_id=? AND kind='request' "
                                "AND status='pending'", (pid, user["id"]), one=True))
    return s


# ---------- лобби моей пати ----------
@router.get("/party")
def my_lobby(user=Depends(auth.current_user)):
    """Всё для экрана лобби: участники на подиумах, совместимость, слабое звено, заявки, варианты жилья."""
    p = party_of(user["id"])
    invites = db.q("SELECT i.id, i.party_id, p.name, i.from_id FROM party_invites i JOIN parties p ON p.id = i.party_id "
                   "WHERE i.user_id = ? AND i.kind = 'invite' AND i.status = 'pending'", (user["id"],))
    for inv in invites:
        inv["party"] = party_summary(db.q("SELECT * FROM parties WHERE id = ?", (inv["party_id"],), one=True), user)
    if not p:
        return {"party": None, "invites": invites}
    members = _members_df(p["id"])
    friends = friend_ids(user["id"])
    compat = party_ai.party_compat(engine.match_model, members)
    pending = db.q("SELECT i.id, i.user_id, i.kind FROM party_invites i WHERE i.party_id = ? AND i.status = 'pending'",
                   (p["id"],))
    for r in pending:
        u = db.q("SELECT * FROM users WHERE id = ?", (r["user_id"],), one=True)
        r["user"] = public_user(u, user, friends)
    # для каждого участника — его совместимость с остальными (для подиума)
    per_member = {}
    for pr in compat.get("pairs", []):
        for a, b in ((pr["a"], pr["b"]), (pr["b"], pr["a"])):
            per_member.setdefault(a, []).append(pr["p"])
    return {
        "party": party_summary(p, user) | {"chosen_lid": p["chosen_lid"]},
        "members": [public_user(r, user, friends) | {
            "is_leader": int(r["id"]) == p["leader_id"],
            "avg_compat": round(sum(per_member.get(int(r["id"]), [1])) / len(per_member.get(int(r["id"]), [1])), 3)
            if per_member.get(int(r["id"])) else None} for r in members.to_dict("records")],
        "compat": compat, "pending": pending, "invites": invites,
    }


@router.get("/party/suggest")
def suggest_people(user=Depends(auth.current_user)):
    """ИИ: кого позвать, чтобы совместимость пати выросла сильнее всего."""
    p = _my_party(user)
    members = _members_df(p["id"])
    cand = users_df("is_banned = 0 AND (email IS NULL OR email NOT LIKE '%@demo.koshuna.kg') AND id NOT IN (SELECT user_id FROM party_members)")
    if (p.get("gender") or "any") != "any":
        cand = cand[cand.gender == p["gender"]]
    if p["university"]:  # сначала свой вуз и соседние районы — так ближе к реальности
        cand = cand.assign(_same=(cand.university == p["university"])).sort_values("_same", ascending=False)
    # сначала настоящие люди (их можно позвать), потом демо-профили — чтобы было видно, как работает ИИ
    real = party_ai.suggest(engine.match_model, members, cand[cand.is_demo == 0].head(400), k=6)
    demo = party_ai.suggest(engine.match_model, members, cand[cand.is_demo == 1].head(400), k=8 - min(len(real), 4))
    top = pd.concat([real, demo])
    friends = friend_ids(user["id"])
    return {"base": party_ai.party_compat(engine.match_model, members).get("score"),
            "items": [public_user(r, user, friends) | {"new_score": round(float(r["new_score"]), 3),
                                                       "delta": round(float(r["delta"]), 3)}
                      for r in top.to_dict("records")]}


# ---------- приглашения и заявки ----------
@router.post("/party/invite")
def invite(body: UserRef, user=Depends(auth.current_user)):
    p = _my_party(user)
    other = db.q("SELECT * FROM users WHERE id = ?", (body.user_id,), one=True)
    if not other or other["is_banned"]:
        raise HTTPException(404, "Пользователь не найден")
    if party_of(other["id"]):
        raise HTTPException(409, "Человек уже в другой пати")
    if not gender_ok(p, other):
        raise HTTPException(400, GENDER_ERR[p["gender"]])
    if len(party_member_ids(p["id"])) >= p["size_max"]:
        raise HTTPException(409, "В пати нет мест")
    req = db.q("SELECT id FROM party_invites WHERE party_id=? AND user_id=? AND kind='request' AND status='pending'",
               (p["id"], other["id"]), one=True)
    if other["is_demo"]:  # демо-профиль соглашается сразу — так видно, как меняется совместимость пати
        _join(p["id"], other["id"])
        return {"status": "joined"}
    if req:  # человек сам просился — приглашение = согласие
        db.ex("UPDATE party_invites SET status='accepted' WHERE id=?", (req["id"],))
        _join(p["id"], other["id"])
        notify(other["id"], "party_accepted", {"party": p["name"]}, "#/party")
        return {"status": "joined"}
    db.ex("INSERT INTO party_invites (party_id, user_id, kind, from_id) VALUES (?, ?, 'invite', ?) "
          "ON CONFLICT(party_id, user_id, kind) DO UPDATE SET status='pending', from_id=excluded.from_id",
          (p["id"], other["id"], user["id"]))
    notify(other["id"], "party_invite", {"party": p["name"], "who": user["name"]}, "#/party")
    return {"status": "invited"}


@router.post("/parties/{pid}/request")
def request_join(pid: int, user=Depends(auth.current_user)):
    p = db.q("SELECT * FROM parties WHERE id = ?", (pid,), one=True)
    if not p or not p["is_open"]:
        raise HTTPException(404, "Открытая пати не найдена")
    if p["is_demo"]:
        raise HTTPException(400, "Это демо-пати — создайте свою или попроситесь в настоящую")
    if party_of(user["id"]):
        raise HTTPException(409, "Вы уже в пати")
    if not gender_ok(p, user):
        raise HTTPException(400, GENDER_ERR[p["gender"]])
    db.ex("INSERT INTO party_invites (party_id, user_id, kind, from_id) VALUES (?, ?, 'request', ?) "
          "ON CONFLICT(party_id, user_id, kind) DO UPDATE SET status='pending'", (pid, user["id"], user["id"]))
    if p["leader_id"]:
        notify(p["leader_id"], "party_request", {"party": p["name"], "who": user["name"]}, "#/party")
    return {"status": "requested"}


@router.post("/party-invites/{iid}/{action}")
def answer_invite(iid: int, action: str, user=Depends(auth.current_user)):
    if action not in ("accept", "decline"):
        raise HTTPException(404, "Неизвестное действие")
    inv = db.q("SELECT * FROM party_invites WHERE id = ? AND status = 'pending'", (iid,), one=True)
    if not inv:
        raise HTTPException(404, "Приглашение не найдено")
    p = db.q("SELECT * FROM parties WHERE id = ?", (inv["party_id"],), one=True)
    # приглашение принимает сам приглашённый; заявку — лидер пати
    if inv["kind"] == "invite" and inv["user_id"] != user["id"]:
        raise HTTPException(403, "Это не ваше приглашение")
    if inv["kind"] == "request" and p["leader_id"] != user["id"]:
        raise HTTPException(403, "Заявки принимает лидер пати")
    if action == "accept":
        _join(p["id"], inv["user_id"])
        if inv["kind"] == "request":  # лидер принял заявку — сообщаем тому, кто просился
            notify(inv["user_id"], "party_accepted", {"party": p["name"]}, "#/party")
        else:  # человек принял приглашение — сообщаем остальным в пати
            notify_many(party_member_ids(p["id"]), "party_joined", {"party": p["name"], "who": user["name"]}, "#/party",
                        skip=user["id"])
    db.ex("UPDATE party_invites SET status = ? WHERE id = ?", ("accepted" if action == "accept" else "declined", iid))
    return {"ok": True}


def leave_party(user):
    p = party_of(user["id"])
    if not p:
        return
    db.ex("DELETE FROM party_members WHERE user_id = ?", (user["id"],))
    roommates.left(p["id"], user["id"])
    rest = party_member_ids(p["id"])
    if not rest:
        db.ex("DELETE FROM parties WHERE id = ?", (p["id"],))
    elif p["leader_id"] == user["id"]:
        db.ex("UPDATE parties SET leader_id = ? WHERE id = ?", (rest[0], p["id"]))  # лидерство — следующему


@router.post("/party/leave")
def leave(user=Depends(auth.current_user)):
    leave_party(user)
    return {"ok": True}


@router.post("/party/kick")
def kick(body: UserRef, user=Depends(auth.current_user)):
    p = _my_party(user)
    _leader_only(p, user)
    if body.user_id == user["id"]:
        raise HTTPException(400, "Чтобы уйти самому, нажмите «Выйти»")
    if body.user_id not in party_member_ids(p["id"]):
        raise HTTPException(404, "Этого человека нет в пати")
    db.ex("DELETE FROM party_members WHERE party_id = ? AND user_id = ?", (p["id"], body.user_id))
    roommates.left(p["id"], body.user_id)
    db.ex("DELETE FROM party_invites WHERE party_id = ? AND user_id = ?", (p["id"], body.user_id))  # чтобы мог снова попроситься
    notify(body.user_id, "party_kicked", {"party": p["name"]}, "#/party")
    return {"ok": True}


# ---------- жильё для пати ----------
@router.get("/party/homes")
def party_homes(user=Depends(auth.current_user)):
    """ИИ-подбор: квартиры и дома под всю пати + варианты, которые кинули участники, с голосами."""
    p = _my_party(user)
    members = _members_df(p["id"])
    picks = party_ai.listings_for_party(engine.visible(), members, engine.unis, top=25)
    names = dict(zip(members.id, members.name))
    for it in picks:
        it["listing"] = listing_json(listing_by_lid(it["lid"]))
    shared = db.q("SELECT lid, added_by FROM party_listings WHERE party_id = ? ORDER BY created_at DESC", (p["id"],))
    votes = db.q("SELECT lid, user_id, vote FROM party_votes WHERE party_id = ?", (p["id"],))
    pick_by_lid = {it["lid"]: it for it in picks}
    options = []
    for s in shared:
        row = listing_by_lid(s["lid"])
        if row is None:
            continue
        v = [x for x in votes if x["lid"] == s["lid"]]
        fit = pick_by_lid.get(s["lid"]) or (party_ai.listings_for_party(
            engine.listings[engine.listings.lid == s["lid"]], members, engine.unis, top=1) or [None])[0]
        options.append({"lid": s["lid"], "added_by": names.get(s["added_by"]), "listing": listing_json(row),
                        "fit": fit, "likes": sum(x["vote"] > 0 for x in v), "dislikes": sum(x["vote"] < 0 for x in v),
                        "my_vote": next((x["vote"] for x in v if x["user_id"] == user["id"]), 0)})
    options.sort(key=lambda o: -(o["likes"] - o["dislikes"]))
    return {"members": [{"id": int(r["id"]), "name": r["name"], "university": r["university"],
                         "transport": r["transport"], "budget": int(r["budget"])} for r in members.to_dict("records")],
            "unis": engine.unis[engine.unis.university.isin(members.university)].to_dict("records"),
            "picks": picks, "options": options, "chosen_lid": p["chosen_lid"]}


@router.post("/party/options")
def share_option(body: LidIn, user=Depends(auth.current_user)):
    p = _my_party(user)
    if listing_by_lid(body.lid) is None:
        raise HTTPException(404, "Объявление не найдено")
    db.ex("INSERT INTO party_listings (party_id, lid, added_by) VALUES (?, ?, ?) ON CONFLICT DO NOTHING", (p["id"], body.lid, user["id"]))
    return {"ok": True}


@router.post("/party/vote")
def vote(body: VoteIn, user=Depends(auth.current_user)):
    p = _my_party(user)
    db.ex("INSERT INTO party_listings (party_id, lid, added_by) VALUES (?, ?, ?) ON CONFLICT DO NOTHING", (p["id"], body.lid, user["id"]))
    if body.vote == 0:
        db.ex("DELETE FROM party_votes WHERE party_id=? AND lid=? AND user_id=?", (p["id"], body.lid, user["id"]))
    else:
        db.ex("INSERT INTO party_votes (party_id, lid, user_id, vote) VALUES (?, ?, ?, ?) "
              "ON CONFLICT(party_id, lid, user_id) DO UPDATE SET vote = excluded.vote",
              (p["id"], body.lid, user["id"], body.vote))
    return {"ok": True}


@router.post("/party/choose")
def choose(body: LidIn, user=Depends(auth.current_user)):
    p = _my_party(user)
    _leader_only(p, user)
    db.ex("UPDATE parties SET chosen_lid = ? WHERE id = ?", (body.lid or None, p["id"]))
    if body.lid:
        notify_many(party_member_ids(p["id"]), "home_chosen", {"party": p["name"]}, "#/party/homes", skip=user["id"])
    return {"ok": True}
