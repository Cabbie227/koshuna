"""Тестовые аккаунты для живого демо на защите (только для локальной/демо-базы).

Запуск:  python -m scripts.seed_demo_users
Создаёт трёх настоящих (не демо) пользователей, которых можно приглашать в пати и которым можно писать.
Пароль у всех одинаковый — это тестовые аккаунты, не используйте его нигде больше.
Модератор: добавьте nazar@koshuna.kg в переменную KOSHUNA_MODERATORS при запуске сервера.
"""
import json

from server import auth, db

PASSWORD = "koshuna-demo-2026"
BASE = dict(origin="", district="Кырман", occupation="study", hobbies="", payment="parents", deposit_ok=1, budget=15000,
            bedtime=24, cleanliness=4, smoking=0, ok_with_smoking=0, guests=2, noise=2, languages="кыргызский|русский",
            interests="футбол|программирование", room_share_max=2, transport="transit", pref_gender="any",
            pref_age_min=None, pref_age_max=None, zodiac="", about="", telegram="", privacy_home="friends",
            university="Международный университет Ала-Тоо")
USERS = [
    ("nazar@koshuna.kg", dict(name="Назар", gender="м", age=19, origin="Бишкек", zodiac="leo", telegram="nazar_dev",
                              avatar={"skin": 1, "hair": 3, "hairColor": 0, "eyes": 1, "mouth": 3, "acc": 3, "bg": 0})),
    ("aibek@koshuna.kg", dict(name="Айбек", gender="м", age=20, origin="Нарын", occupation="study_work", payment="work",
                              budget=14000, transport="bike", hobbies="бариста по выходным, футбол", telegram="aibek_kg",
                              avatar={"skin": 2, "hair": 3, "hairColor": 0, "eyes": 1, "mouth": 0, "acc": 1, "bg": 2})),
    ("asel@koshuna.kg", dict(name="Асель", gender="ж", age=19, origin="Ош", budget=13000, interests="книги|музыка",
                             transport="ecar", avatar={"skin": 1, "hair": 2, "hairColor": 2, "eyes": 2, "mouth": 0, "acc": 0, "bg": 3})),
]

if __name__ == "__main__":
    from server.state import engine  # noqa: F401 — создаёт таблицы и демо-данные, если базы ещё нет
    for email, extra in USERS:
        if db.q("SELECT id FROM users WHERE email = ?", (email,), one=True):
            print("уже есть:", email)
            continue
        row = BASE | extra
        row["avatar"] = json.dumps(row["avatar"])
        cols = db.USER_FIELDS
        db.ex(f"INSERT INTO users (email, password_hash, {', '.join(cols)}) VALUES (?, ?, {', '.join('?' * len(cols))})",
              (email, auth.hash_password(PASSWORD), *[row[c] for c in cols]))
        print("создан:", email)
