"""Аккаунты: почта + пароль, сессии через cookie.

- Пароль никогда не хранится как есть: храним соль и хэш scrypt (медленная функция, подбирать долго).
- После входа сервер кладёт в httpOnly-cookie случайный токен (JavaScript на странице его не видит).
  В базе хранится только SHA-256 от токена — даже утечка базы не даёт войти в чужой аккаунт.
- Модераторы задаются переменной окружения KOSHUNA_MODERATORS (почты через запятую).
"""
import hashlib
import hmac
import os
import secrets
from typing import Optional

from fastapi import Cookie, HTTPException, Request, Response

from server import db

COOKIE = "koshuna_session"
MODERATORS = {e.strip().lower() for e in os.environ.get("KOSHUNA_MODERATORS", "").split(",") if e.strip()}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return f"scrypt${salt.hex()}${h.hex()}"


def check_password(password: str, stored: Optional[str]) -> bool:
    if not stored:
        return False
    _, salt, h = stored.split("$")
    test = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(test.hex(), h)  # сравнение за одинаковое время — защита от атак по таймингу


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(request: Request, response: Response, user_id: int):
    token = secrets.token_urlsafe(32)
    db.ex("INSERT INTO sessions (token_hash, user_id) VALUES (?, ?)", (_token_hash(token), user_id))
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, max_age=60 * 60 * 24 * 90, httponly=True, samesite="lax", secure=https)


def end_session(response: Response, token: Optional[str]):
    if token:
        db.ex("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
    response.delete_cookie(COOKIE)


def user_from_token(token: Optional[str]):
    if not token:
        return None
    u = db.q("SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
             (_token_hash(token),), one=True)
    if u and u["email"] and u["email"].lower() in MODERATORS and not u["is_moderator"]:
        db.ex("UPDATE users SET is_moderator = 1 WHERE id = ?", (u["id"],))
        u["is_moderator"] = 1
    return u


# --- зависимости FastAPI: подставляются в обработчики автоматически ---
def optional_user(koshuna_session: Optional[str] = Cookie(default=None)):
    return user_from_token(koshuna_session)


def current_user(koshuna_session: Optional[str] = Cookie(default=None)):
    u = user_from_token(koshuna_session)
    if not u:
        raise HTTPException(401, "Войдите в аккаунт")
    if u["is_banned"]:
        raise HTTPException(403, "Аккаунт заблокирован модератором")
    return u


def moderator(koshuna_session: Optional[str] = Cookie(default=None)):
    u = current_user(koshuna_session)
    if not u["is_moderator"]:
        raise HTTPException(403, "Только для модератора")
    return u
