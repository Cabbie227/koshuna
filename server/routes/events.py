"""Ивенты: мой вуз / по соседству / общий. «Пойду», список участников, рекомендации по интересам."""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException

from server import auth, db
from server.schemas import EventIn

router = APIRouter(prefix="/api")


def event_json(e: dict, user: dict) -> dict:
    going = db.q("SELECT u.id, u.name, u.avatar FROM event_going g JOIN users u ON u.id = g.user_id WHERE g.event_id = ?",
                 (e["id"],))
    mine = (user.get("interests") or "").split("|")
    return {**{k: e[k] for k in ["id", "scope", "university", "district", "title", "description", "category",
                                 "starts_at", "place", "lat", "lon", "capacity", "creator_id"]},
            "creator": db.q("SELECT name FROM users WHERE id = ?", (e["creator_id"],), one=True),
            "going": [{"id": g["id"], "name": g["name"], "avatar": json.loads(g["avatar"] or "{}")} for g in going],
            "i_go": any(g["id"] == user["id"] for g in going),
            "recommended": bool(e["category"]) and e["category"] in mine,
            "can_delete": e["creator_id"] == user["id"] or bool(user["is_moderator"])}


@router.get("/events")
def list_events(scope: str = "global", user=Depends(auth.current_user)):
    now = datetime.now().isoformat(timespec="minutes")
    if scope == "uni":
        rows = db.q("SELECT * FROM events WHERE scope = 'uni' AND university = ? AND starts_at >= ? ORDER BY starts_at",
                    (user["university"], now))
    elif scope == "nearby":
        rows = db.q("SELECT * FROM events WHERE scope = 'nearby' AND district = ? AND starts_at >= ? ORDER BY starts_at",
                    (user["district"], now))
    else:
        rows = db.q("SELECT * FROM events WHERE scope = 'global' AND starts_at >= ? ORDER BY starts_at", (now,))
    items = [event_json(e, user) for e in rows]
    items.sort(key=lambda e: (not e["recommended"], e["starts_at"]))  # сначала то, что совпадает с интересами
    return {"items": items}


@router.post("/events")
def create_event(body: EventIn, user=Depends(auth.current_user)):
    if body.scope == "nearby" and not user["district"]:
        raise HTTPException(422, "Укажите свой район в профиле, чтобы создавать ивенты по соседству")
    if body.starts_at < datetime.now().isoformat(timespec="minutes"):
        raise HTTPException(422, "Дата ивента уже прошла")
    eid = db.ex("INSERT INTO events (scope, university, district, title, description, category, starts_at, place, lat, "
                "lon, capacity, creator_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (body.scope, user["university"], user["district"], body.title, body.description, body.category,
                 body.starts_at, body.place, body.lat, body.lon, body.capacity, user["id"]))
    db.ex("INSERT INTO event_going (event_id, user_id) VALUES (?, ?)", (eid, user["id"]))
    return {"id": eid}


@router.post("/events/{eid}/go")
def toggle_go(eid: int, user=Depends(auth.current_user)):
    e = db.q("SELECT * FROM events WHERE id = ?", (eid,), one=True)
    if not e:
        raise HTTPException(404, "Ивент не найден")
    if db.q("SELECT 1 FROM event_going WHERE event_id = ? AND user_id = ?", (eid, user["id"]), one=True):
        db.ex("DELETE FROM event_going WHERE event_id = ? AND user_id = ?", (eid, user["id"]))
        return {"going": False}
    n = db.q("SELECT COUNT(*) AS n FROM event_going WHERE event_id = ?", (eid,), one=True)["n"]
    if e["capacity"] and n >= e["capacity"]:
        raise HTTPException(409, "Мест больше нет")
    db.ex("INSERT INTO event_going (event_id, user_id) VALUES (?, ?)", (eid, user["id"]))
    return {"going": True}


@router.delete("/events/{eid}")
def delete_event(eid: int, user=Depends(auth.current_user)):
    e = db.q("SELECT * FROM events WHERE id = ?", (eid,), one=True)
    if not e:
        raise HTTPException(404, "Ивент не найден")
    if e["creator_id"] != user["id"] and not user["is_moderator"]:
        raise HTTPException(403, "Удалить может автор или модератор")
    db.ex("DELETE FROM events WHERE id = ?", (eid,))
    return {"ok": True}
