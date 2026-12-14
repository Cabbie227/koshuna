"""Уведомления (колокольчик) и подключение Telegram."""
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from server import auth, db, notify

router = APIRouter(prefix="/api")

PARTY_KINDS = ("party_invite", "party_request", "party_accepted", "party_joined", "party_kicked", "home_chosen",
               "party_stage", "home_offer")


@router.get("/notifications/count")
def count(user=Depends(auth.current_user)):
    """Лёгкий запрос для счётчиков: сайт спрашивает его раз в 15 секунд."""
    rows = db.q("SELECT kind, COUNT(*) AS n FROM notifications WHERE user_id = ? AND is_read = 0 GROUP BY kind", (user["id"],))
    by = {r["kind"]: r["n"] for r in rows}
    return {"total": sum(by.values()), "party": sum(by.get(k, 0) for k in PARTY_KINDS), "chat": by.get("message", 0),
            "people": by.get("friend_request", 0) + by.get("friend_accepted", 0) + by.get("review_new", 0)}


@router.get("/notifications")
def items(user=Depends(auth.current_user)):
    rows = db.q("SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 30", (user["id"],))
    return {"items": [{"id": r["id"], "kind": r["kind"], "params": json.loads(r["params"] or "{}"), "link": r["link"],
                       "read": bool(r["is_read"]), "created_at": r["created_at"]} for r in rows]}


@router.post("/notifications/read")
def mark_read(link: str = "", user=Depends(auth.current_user)):
    """Без link — прочитать всё; с link — только уведомления, ведущие на эту страницу."""
    if link:
        db.ex("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND link = ?", (user["id"], link))
    else:
        db.ex("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
    return {"ok": True}


@router.get("/telegram")
def tg_status(user=Depends(auth.current_user)):
    if not notify.TOKEN:
        return {"enabled": False}
    row = db.q("SELECT chat_id FROM tg_links WHERE user_id = ?", (user["id"],), one=True)
    name = notify.bot_username()
    return {"enabled": bool(name), "linked": bool(row and row["chat_id"]),
            "link": f"https://t.me/{name}?start={notify.link_code(user['id'])}" if name else None}


@router.delete("/telegram")
def tg_unlink(user=Depends(auth.current_user)):
    db.ex("UPDATE tg_links SET chat_id = NULL WHERE user_id = ?", (user["id"],))
    return {"ok": True}


@router.post("/telegram/webhook")
async def tg_webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default="")):
    if not notify.TOKEN or x_telegram_bot_api_secret_token != notify.WEBHOOK_SECRET:
        raise HTTPException(403, "forbidden")
    notify.handle_update(await request.json())
    return {"ok": True}
