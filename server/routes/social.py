"""Друзья, чаты (пати и личка), ИИ-фильтр сообщений, жалобы и модерация.

Каналы чата — это просто строки:
  party:<id>      — закрытый чат пати
  dm:<a>:<b>      — личка (a < b — id двух людей)
Сообщения браузер забирает раз в пару секунд (polling): просто и надёжно для демо.
"""
import json
import time
import urllib.parse
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException

from models import chat_filter
from server import auth, db
from server.notify import notify, notify_many
from server.schemas import MessageIn, UserRef
from server.state import engine, friend_ids, listing_by_lid, listing_json, party_of, public_user

router = APIRouter(prefix="/api")
REPORTS_TO_HIDE = 3
_recent = defaultdict(deque)  # антифлуд: время последних сообщений каждого пользователя


# ---------- друзья ----------
@router.get("/friends")
def friends(user=Depends(auth.current_user)):
    rows = db.q("SELECT * FROM friends WHERE (from_id = ? OR to_id = ?) AND status IN ('pending', 'accepted')",
                (user["id"], user["id"]))
    fr = friend_ids(user["id"])
    out = {"friends": [], "incoming": [], "outgoing": []}
    for r in rows:
        other_id = r["to_id"] if r["from_id"] == user["id"] else r["from_id"]
        u = db.q("SELECT * FROM users WHERE id = ?", (other_id,), one=True)
        if not u:
            continue
        item = {"request_id": r["id"], "user": public_user(u, user, fr)}
        if r["status"] == "accepted":
            out["friends"].append(item)
        else:
            out["incoming" if r["to_id"] == user["id"] else "outgoing"].append(item)
    return out


@router.post("/friends")
def add_friend(body: UserRef, user=Depends(auth.current_user)):
    other = db.q("SELECT * FROM users WHERE id = ?", (body.user_id,), one=True)
    if not other or other["id"] == user["id"]:
        raise HTTPException(404, "Пользователь не найден")
    if other["is_demo"]:  # демо-профиль принимает заявку сразу — чтобы было видно, как работают друзья
        db.ex("INSERT INTO friends (from_id, to_id, status) VALUES (?, ?, 'accepted') "
              "ON CONFLICT(from_id, to_id) DO UPDATE SET status='accepted'", (user["id"], other["id"]))
        return {"status": "accepted"}
    back = db.q("SELECT id FROM friends WHERE from_id = ? AND to_id = ?", (other["id"], user["id"]), one=True)
    if back:  # он уже звал меня в друзья — сразу взаимно
        db.ex("UPDATE friends SET status = 'accepted' WHERE id = ?", (back["id"],))
        notify(other["id"], "friend_accepted", {"who": user["name"]}, f"#/u/{user['id']}")
        return {"status": "accepted"}
    db.ex("INSERT INTO friends (from_id, to_id) VALUES (?, ?) ON CONFLICT(from_id, to_id) DO UPDATE SET status='pending'",
          (user["id"], other["id"]))
    notify(other["id"], "friend_request", {"who": user["name"]}, "#/people/friends")
    return {"status": "sent"}


@router.post("/friends/{rid}/{action}")
def answer_friend(rid: int, action: str, user=Depends(auth.current_user)):
    if action not in ("accept", "decline"):
        raise HTTPException(404, "Неизвестное действие")
    req = db.q("SELECT from_id FROM friends WHERE id = ? AND to_id = ? AND status = 'pending'", (rid, user["id"]), one=True)
    n = db.ex("UPDATE friends SET status = ? WHERE id = ? AND to_id = ? AND status = 'pending'",
              ("accepted" if action == "accept" else "declined", rid, user["id"]))
    if not n:
        raise HTTPException(404, "Заявка не найдена")
    if action == "accept":
        notify(req["from_id"], "friend_accepted", {"who": user["name"]}, f"#/u/{user['id']}")
    return {"ok": True}


@router.delete("/friends/{uid}")
def remove_friend(uid: int, user=Depends(auth.current_user)):
    db.ex("DELETE FROM friends WHERE (from_id = ? AND to_id = ?) OR (from_id = ? AND to_id = ?)",
          (user["id"], uid, uid, user["id"]))
    return {"ok": True}


# ---------- чаты ----------
def dm_channel(a: int, b: int) -> str:
    return f"dm:{min(a, b)}:{max(a, b)}"


DEMO_REPLY = ("Привет, {name}! Я демо-профиль: так выглядит переписка в koshuna. Живой человек ответил бы здесь, "
              "а тебе пришло бы уведомление — в колокольчик и в Telegram, если подключишь бота.")


def auto_reply_if_demo(channel: str, other_id: int, user: dict):
    """Демо-профиль отвечает один раз за 30 минут — чтобы было видно, что переписка работает, и не было спама."""
    other = db.q("SELECT id, is_demo FROM users WHERE id = ?", (other_id,), one=True)
    if not other or not other["is_demo"]:
        return
    recent = db.q("SELECT 1 FROM messages WHERE channel = ? AND user_id = ? AND body LIKE ? AND created_at >= ?",
                  (channel, other_id, "%демо-профиль%",
                   time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - 1800))), one=True)
    if not recent:
        db.ex("INSERT INTO messages (channel, user_id, body) VALUES (?, ?, ?)",
              (channel, other_id, DEMO_REPLY.format(name=user["name"])))


def check_access(channel: str, user: dict, write=False):
    """Кто может читать и писать в канал."""
    if channel.startswith("party:"):
        p = party_of(user["id"])
        if not p or str(p["id"]) != channel[6:]:
            raise HTTPException(403, "Чат только для участников пати")
        return
    if channel.startswith("dm:"):
        try:
            a, b = map(int, channel[3:].split(":"))
        except ValueError:
            raise HTTPException(404, "Неизвестный чат")
        if user["id"] not in (a, b):
            raise HTTPException(403, "Это чужая переписка")
        other = db.q("SELECT is_demo, is_banned FROM users WHERE id = ?", (b if a == user["id"] else a,), one=True)
        if not other:
            raise HTTPException(404, "Собеседник не найден")
        return
    raise HTTPException(404, "Неизвестный чат")


def _attachment(m: dict, user: dict):
    if m["attach_type"] == "listing":
        row = listing_by_lid(m["attach_id"])
        return None if row is None else {"type": "listing", "listing": listing_json(row)}
    if m["attach_type"] == "party":
        from server.routes.parties import party_summary
        p = db.q("SELECT * FROM parties WHERE id = ?", (int(m["attach_id"]),), one=True)
        return None if not p else {"type": "party", "party": party_summary(p, user)}
    return None


def message_json(m: dict, user: dict) -> dict:
    return {"id": m["id"], "channel": m["channel"], "body": "" if m["deleted"] else m["body"],
            "deleted": bool(m["deleted"]), "flag": m["flag"], "hidden": bool(m["hidden"]),
            "created_at": m["created_at"], "mine": m["user_id"] == user["id"],
            "user": {"id": m["user_id"], "name": m["name"], "avatar": m["avatar"], "verified": bool(m["verified"]),
                     "is_demo": bool(m["is_demo"]), "is_moderator": bool(m["is_moderator"])},
            "attachment": None if m["deleted"] else _attachment(m, user)}


@router.get("/chats")
def my_chats(user=Depends(auth.current_user)):
    """Список моих чатов с последним сообщением."""
    chans = []
    p = party_of(user["id"])
    if p:
        chans.append({"channel": f"party:{p['id']}", "kind": "party", "title": p["name"]})
    dms = db.q("SELECT DISTINCT channel FROM messages WHERE channel LIKE 'dm:%' AND "
               "(channel LIKE ? OR channel LIKE ?)", (f"dm:{user['id']}:%", f"dm:%:{user['id']}"))
    for d in dms:
        a, b = map(int, d["channel"][3:].split(":"))
        other = db.q("SELECT * FROM users WHERE id = ?", (b if a == user["id"] else a,), one=True)
        if other:
            chans.append({"channel": d["channel"], "kind": "dm", "title": other["name"],
                          "user": public_user(other, user)})
    for c in chans:
        last = db.q("SELECT m.body, m.created_at, m.id, m.hidden, m.user_id, u.name FROM messages m JOIN users u ON u.id = m.user_id "
                    "WHERE channel = ? AND deleted = 0 ORDER BY m.id DESC LIMIT 1", (c["channel"],), one=True)
        if last and last["hidden"] and last["user_id"] != user["id"]:
            last["body"], last["hidden"] = "", True  # текст скрытого ИИ-фильтром сообщения не светим даже в превью
        c["last"] = last
    return {"items": chans}


@router.get("/chat")
def read_chat(channel: str, after: int = 0, user=Depends(auth.current_user)):
    check_access(channel, user)
    rows = db.q("SELECT m.*, u.name, u.avatar, u.verified, u.is_demo, u.is_moderator FROM messages m "
                "JOIN users u ON u.id = m.user_id WHERE channel = ? AND m.id > ? ORDER BY m.id DESC LIMIT 100",
                (channel, after))
    for r in rows:
        r["avatar"] = json.loads(r["avatar"] or "{}")
    return {"items": [message_json(r, user) for r in reversed(rows)]}


@router.post("/chat")
def send(channel: str, body: MessageIn, user=Depends(auth.current_user)):
    check_access(channel, user, write=True)
    text = body.body.strip()
    if not text and not body.attach_type:
        raise HTTPException(422, "Пустое сообщение")
    # антифлуд: не больше 6 сообщений за 15 секунд
    now, dq = time.time(), _recent[user["id"]]
    while dq and now - dq[0] > 15:
        dq.popleft()
    if len(dq) >= 6:
        raise HTTPException(429, "Слишком часто — подождите пару секунд")
    dq.append(now)
    if body.attach_type == "listing" and listing_by_lid(body.attach_id or "") is None:
        raise HTTPException(404, "Объявление не найдено")
    # ИИ-фильтр: мошенничество, реклама, увод в другие мессенджеры
    verdict = chat_filter.classify(engine.chat_model, text) if text else {"label": "ok", "score": 0, "hidden": False}
    if channel.startswith("party:") and verdict["label"] == "offplatform":
        verdict = {"label": "ok", "score": 0, "hidden": False}  # внутри своей пати делиться контактами можно
    mid = db.ex("INSERT INTO messages (channel, user_id, body, attach_type, attach_id, flag, flag_score, hidden) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (channel, user["id"], text, body.attach_type, body.attach_id,
                 None if verdict["label"] == "ok" else verdict["label"], verdict["score"], int(verdict["hidden"])))
    _notify_chat(channel, user, verdict["hidden"])
    if channel.startswith("dm:") and not verdict["hidden"]:
        a, b = map(int, channel[3:].split(":"))
        auto_reply_if_demo(channel, b if a == user["id"] else a, user)
    return {"id": mid, "flag": None if verdict["label"] == "ok" else verdict["label"], "hidden": verdict["hidden"]}


def _notify_chat(channel: str, user: dict, hidden: bool):
    """Уведомляем о личке и чате пати. Скрытые ИИ-фильтром сообщения — нет."""
    if hidden:
        return
    link = "#/chat/" + urllib.parse.quote(channel, safe="")
    if channel.startswith("dm:"):
        a, b = map(int, channel.split(":")[1:])
        notify(b if a == user["id"] else a, "message", {"who": user["name"], "chat": user["name"]}, link)
    elif channel.startswith("party:"):
        pid = int(channel.split(":")[1])
        p = db.q("SELECT name FROM parties WHERE id = ?", (pid,), one=True)
        ids = [r["user_id"] for r in db.q("SELECT user_id FROM party_members WHERE party_id = ?", (pid,))]
        notify_many(ids, "message", {"who": user["name"], "chat": p["name"] if p else ""}, link, skip=user["id"])


@router.post("/dm")
def open_dm(body: UserRef, user=Depends(auth.current_user)):
    other = db.q("SELECT * FROM users WHERE id = ?", (body.user_id,), one=True)
    if not other or other["id"] == user["id"]:
        raise HTTPException(404, "Пользователь не найден")
    return {"channel": dm_channel(user["id"], other["id"]), "user": public_user(other, user)}


@router.post("/messages/{mid}/report")
def report(mid: int, user=Depends(auth.current_user)):
    m = db.q("SELECT * FROM messages WHERE id = ?", (mid,), one=True)
    if not m:
        raise HTTPException(404, "Сообщение не найдено")
    check_access(m["channel"], user)
    db.ex("INSERT INTO reports (message_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING", (mid, user["id"]))
    n = db.q("SELECT COUNT(*) AS n FROM reports WHERE message_id = ?", (mid,), one=True)["n"]
    if n >= REPORTS_TO_HIDE:
        db.ex("UPDATE messages SET hidden = 1, flag = COALESCE(flag, 'reported') WHERE id = ?", (mid,))
    return {"reports": n}


# ---------- модерация ----------
@router.delete("/messages/{mid}")
def delete_message(mid: int, user=Depends(auth.current_user)):
    m = db.q("SELECT * FROM messages WHERE id = ?", (mid,), one=True)
    if not m:
        raise HTTPException(404, "Сообщение не найдено")
    if m["user_id"] != user["id"] and not user["is_moderator"]:
        raise HTTPException(403, "Удалять можно только свои сообщения")
    db.ex("UPDATE messages SET deleted = 1 WHERE id = ?", (mid,))
    return {"ok": True}


@router.get("/mod/queue")
def mod_queue(user=Depends(auth.moderator)):
    """Для модератора: сообщения с флагом ИИ или жалобами."""
    rows = db.q("SELECT m.*, u.name, (SELECT COUNT(*) FROM reports r WHERE r.message_id = m.id) AS reports "
                "FROM messages m JOIN users u ON u.id = m.user_id WHERE m.deleted = 0 AND "
                "(m.flag IS NOT NULL OR m.id IN (SELECT message_id FROM reports)) ORDER BY m.id DESC LIMIT 100")
    return {"items": rows}


@router.post("/mod/users/{uid}/{action}")
def mod_user(uid: int, action: str, user=Depends(auth.moderator)):
    sql = {"verify": "verified = 1", "unverify": "verified = 0", "ban": "is_banned = 1", "unban": "is_banned = 0"}
    if action not in sql:
        raise HTTPException(404, "Неизвестное действие")
    db.ex(f"UPDATE users SET {sql[action]} WHERE id = ?", (uid,))
    if action == "ban":
        db.ex("DELETE FROM sessions WHERE user_id = ?", (uid,))
    return {"ok": True}
