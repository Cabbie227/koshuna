"""Уведомления: колокольчик на сайте + (по желанию) Telegram-бот.

Как работает:
- notify(user_id, kind, params, link) кладёт уведомление в таблицу notifications. Сайт раз в 15 секунд
  спрашивает /api/notifications/count и показывает счётчики на колокольчике и вкладках.
- Если человек подключил Telegram (таблица tg_links), то же уведомление уходит ему ботом.
- Демо-профилям уведомления не пишем: это не живые люди.
- Сообщения в чате не спамят: пока прошлое уведомление о том же чате не прочитано, новое не создаётся.

Telegram включается одной переменной окружения TELEGRAM_BOT_TOKEN (токен от @BotFather, вводится в панели
Render, в репозитории его нет). Адрес сайта для кнопки «Открыть» берётся из RENDER_EXTERNAL_URL — Render
задаёт его сам. При старте сервер сообщает Telegram, куда слать сообщения боту (webhook).
"""
import hashlib
import json
import os
import secrets
import threading
import urllib.parse
import urllib.request

from server import db

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
SITE = (os.environ.get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")
# секрет для webhook выводим из токена: Telegram пришлёт его в заголовке, и чужой запрос мы отличим
WEBHOOK_SECRET = hashlib.sha256(("koshuna:" + TOKEN).encode()).hexdigest()[:48] if TOKEN else ""

# тексты для Telegram (на сайте те же события переводятся на РУ/КЫ/EN в браузере)
TG_TEXT = {
    "party_invite": "Тебя позвали в пати «{party}»",
    "party_request": "{who} просится в твою пати «{party}»",
    "party_accepted": "Тебя приняли в пати «{party}»",
    "party_kicked": "Лидер убрал тебя из пати «{party}»",
    "party_joined": "{who} вступил(а) в пати «{party}»",
    "friend_request": "{who} хочет добавить тебя в друзья",
    "friend_accepted": "{who} теперь твой друг",
    "message": "Новое сообщение от {who} в чате «{chat}»",
    "home_chosen": "Пати «{party}» выбрала квартиру",
    "party_stage": "Пати «{party}» теперь: {stage}",
    "home_offer": "{who} предлагает квартиру пати «{party}»",
    "review_new": "{who} оставил(а) тебе отзыв как соседу",
}


def notify(user_id: int, kind: str, params: dict, link: str):
    u = db.q("SELECT id, is_demo FROM users WHERE id = ?", (user_id,), one=True)
    if not u or u["is_demo"]:
        return
    if kind == "message":
        same = db.q("SELECT id FROM notifications WHERE user_id = ? AND kind = 'message' AND link = ? AND is_read = 0",
                    (user_id, link), one=True)
        if same:  # уже есть непрочитанное про этот чат — просто обновляем текст
            db.ex("UPDATE notifications SET params = ? WHERE id = ?", (json.dumps(params, ensure_ascii=False), same["id"]))
            return
    db.ex("INSERT INTO notifications (user_id, kind, params, link) VALUES (?, ?, ?, ?)",
          (user_id, kind, json.dumps(params, ensure_ascii=False), link))
    tg = db.q("SELECT chat_id FROM tg_links WHERE user_id = ? AND chat_id IS NOT NULL", (user_id,), one=True)
    if tg and TOKEN:
        text = TG_TEXT.get(kind, kind).format(**{k: str(v) for k, v in params.items()})
        button = {"inline_keyboard": [[{"text": "Открыть koshuna", "url": f"{SITE}/{link}"}]]} if SITE.startswith("https://") else None
        send_tg(tg["chat_id"], text, button)


def notify_many(user_ids, kind, params, link, skip=None):
    for uid in set(user_ids) - {skip}:
        notify(uid, kind, params, link)


# ---------- Telegram ----------
def _call(method: str, payload: dict):
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
                                 data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def send_tg(chat_id, text, markup=None):
    """Отправка в фоне: запрос пользователя не ждёт Telegram и не падает, если тот недоступен."""
    payload = {"chat_id": chat_id, "text": text, **({"reply_markup": markup} if markup else {})}
    threading.Thread(target=lambda: _safe(_call, "sendMessage", payload), daemon=True).start()


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:  # сеть, неверный токен, человек заблокировал бота — сайт работает дальше
        print("telegram:", type(e).__name__, str(e)[:200])


_bot_name = None


def bot_username():
    global _bot_name
    if TOKEN and _bot_name is None:
        r = _safe(_call, "getMe", {})
        _bot_name = (r or {}).get("result", {}).get("username") or ""
    return _bot_name


def link_code(user_id: int) -> str:
    row = db.q("SELECT code FROM tg_links WHERE user_id = ?", (user_id,), one=True)
    if row:
        return row["code"]
    code = secrets.token_urlsafe(12)
    db.ex("INSERT INTO tg_links (user_id, code) VALUES (?, ?)", (user_id, code))
    return code


def setup_webhook():
    """При старте говорим Telegram, куда присылать сообщения боту (нужен публичный https-адрес сайта)."""
    if TOKEN and SITE.startswith("https://"):
        threading.Thread(target=lambda: _safe(_call, "setWebhook", {
            "url": f"{SITE}/api/telegram/webhook", "secret_token": WEBHOOK_SECRET,
            "allowed_updates": ["message"]}), daemon=True).start()


def handle_update(update: dict):
    """Сообщение боту: «/start <код>» привязывает аккаунт, «/stop» отвязывает."""
    msg = update.get("message") or {}
    chat_id, text = str((msg.get("chat") or {}).get("id", "")), (msg.get("text") or "").strip()
    if not chat_id:
        return
    if text.startswith("/start"):
        code = text.split(maxsplit=1)[1] if " " in text else ""
        row = db.q("SELECT user_id FROM tg_links WHERE code = ?", (code,), one=True) if code else None
        if row:
            db.ex("UPDATE tg_links SET chat_id = NULL WHERE chat_id = ?", (chat_id,))  # один Telegram — один аккаунт
            db.ex("UPDATE tg_links SET chat_id = ? WHERE user_id = ?", (chat_id, row["user_id"]))
            name = db.q("SELECT name FROM users WHERE id = ?", (row["user_id"],), one=True)["name"]
            send_tg(chat_id, f"Готово, {name}! Теперь уведомления koshuna будут приходить сюда. Отключить: /stop")
        else:
            send_tg(chat_id, "Привет! Чтобы получать уведомления, нажми «Подключить Telegram» в профиле на сайте koshuna.")
    elif text.startswith("/stop"):
        db.ex("UPDATE tg_links SET chat_id = NULL WHERE chat_id = ?", (chat_id,))
        send_tg(chat_id, "Уведомления отключены. Включить снова можно в профиле на сайте.")
