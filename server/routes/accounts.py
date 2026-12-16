"""Регистрация, вход, профиль и поиск людей с совместимостью."""
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response

from models import matching
from models import party as party_ai
from server import auth, db
from server.schemas import EmailIn, LoginIn, ProfileIn, RegisterIn
from server.state import drop_user_listings, engine, friend_ids, party_of, public_user, users_df

router = APIRouter(prefix="/api")


def _check_uni(uni: str):
    if uni not in set(engine.unis.university):
        raise HTTPException(422, "Неизвестный университет")


@router.post("/auth/check-email")
def check_email(body: EmailIn):
    """Первый шаг регистрации: сразу сказать, если почта с ошибкой или уже занята, а не на последнем шаге."""
    if db.q("SELECT id FROM users WHERE email = ?", (body.email.lower(),), one=True):
        raise HTTPException(409, "Эта почта уже зарегистрирована — войдите")
    return {"ok": True}


@router.post("/auth/register")
def register(body: RegisterIn, request: Request, response: Response):
    _check_uni(body.university)
    email = body.email.lower()
    if db.q("SELECT id FROM users WHERE email = ?", (email,), one=True):
        raise HTTPException(409, "Эта почта уже зарегистрирована — войдите")
    row = body.to_row()
    cols = db.USER_FIELDS
    uid = db.ex(f"INSERT INTO users (email, password_hash, {', '.join(cols)}) VALUES (?, ?, {', '.join('?' * len(cols))})",
                (email, auth.hash_password(body.password), *[row[c] for c in cols]))
    auth.start_session(request, response, uid)
    return {"id": uid}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    u = db.q("SELECT id, password_hash FROM users WHERE email = ?", (body.email.lower(),), one=True)
    if not u or not auth.check_password(body.password, u["password_hash"]):
        raise HTTPException(401, "Неверная почта или пароль")
    auth.start_session(request, response, u["id"])
    return {"id": u["id"]}


@router.post("/auth/logout")
def logout(response: Response, koshuna_session: Optional[str] = Cookie(default=None)):
    auth.end_session(response, koshuna_session)
    return {"ok": True}


@router.get("/me")
def me(user=Depends(auth.optional_user)):
    if not user:
        return {"user": None}
    return {"user": public_user(user, user)}


@router.put("/me")
def update_me(body: ProfileIn, user=Depends(auth.current_user)):
    _check_uni(body.university)
    row = body.to_row()
    db.ex(f"UPDATE users SET {', '.join(c + ' = ?' for c in db.USER_FIELDS)} WHERE id = ?",
          (*[row[c] for c in db.USER_FIELDS], user["id"]))
    return {"ok": True}


@router.delete("/me")
def delete_me(response: Response, user=Depends(auth.current_user),
              koshuna_session: Optional[str] = Cookie(default=None)):
    from server.routes.parties import leave_party  # чтобы лидерство перешло другому
    if party_of(user["id"]):
        leave_party(user)
    drop_user_listings(user["id"])
    db.ex("DELETE FROM users WHERE id = ?", (user["id"],))
    auth.end_session(response, koshuna_session)
    return {"ok": True}


def compat_with(user: dict, others: pd.DataFrame) -> pd.DataFrame:
    """Совместимость меня с каждым из others + объяснение."""
    if others.empty:
        return others.assign(compatibility=[], why=[])
    me_rows = pd.DataFrame([user] * len(others))
    f = matching.pair_features(me_rows, others).set_index(others.index)
    others = others.assign(compatibility=engine.match_model.predict_proba(f[matching.FEATURES])[:, 1])
    others["why"] = [matching.explain(engine.match_model, f.loc[i]) for i in others.index]
    return others


@router.get("/people")
def people(scope: str = "all", search: str = "", include_demo: bool = True, limit: int = 30,
           user=Depends(auth.current_user)):
    """Люди с процентом совместимости. scope: all / uni / no_party / friends."""
    where, args = ["id != ?", "is_banned = 0", "(email IS NULL OR email NOT LIKE '%@demo.koshuna.kg')"], [user["id"]]  # песочницы демо-входа не показываем
    if not include_demo:
        where.append("is_demo = 0")
    if scope == "uni":
        where.append("university = ?")
        args.append(user["university"])
    if scope == "no_party":
        where.append("id NOT IN (SELECT user_id FROM party_members)")
    if search:
        where.append("name LIKE ?")
        args.append(f"%{search[:40]}%")
    pool = users_df(" AND ".join(where), tuple(args))
    friends = friend_ids(user["id"])
    if scope == "friends":
        pool = pool[pool.id.isin(friends)]
    # фильтры, которые человек задал сам (пол/возраст соседей) — в обе стороны
    pool = pool[[party_ai.allowed_with(user, r) and party_ai.allowed_with(r, user) for r in pool.to_dict("records")]]
    ranked = compat_with(user, pool).sort_values(["compatibility", "is_demo"], ascending=[False, True])  # самые совместимые сверху
    # у сгенерированных демо-людей имена повторяются — в выдаче оставляем одного с таким именем
    ranked = ranked[~(ranked.is_demo.astype(bool) & ranked.duplicated("name"))]
    top = ranked.head(limit)
    return {"items": [public_user(r, user, friends) | {"compatibility": round(float(r["compatibility"]), 3),
                                                        "why": r["why"]} for r in top.to_dict("records")]}


@router.get("/users/{uid}")
def user_profile(uid: int, user=Depends(auth.current_user)):
    u = db.q("SELECT * FROM users WHERE id = ?", (uid,), one=True)
    if not u:
        raise HTTPException(404, "Пользователь не найден")
    out = public_user(u, user)
    if uid != user["id"]:
        c = compat_with(user, pd.DataFrame([u])).iloc[0]
        out |= {"compatibility": round(float(c.compatibility), 3), "why": c.why}
        fr = db.q("SELECT * FROM friends WHERE (from_id = ? AND to_id = ?) OR (from_id = ? AND to_id = ?)",
                  (user["id"], uid, uid, user["id"]), one=True)
        out["friend_status"] = (None if not fr else "accepted" if fr["status"] == "accepted"
                                else "sent" if fr["from_id"] == user["id"] else "incoming")
        out["friend_request_id"] = fr["id"] if fr else None
    return out
