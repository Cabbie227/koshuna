"""База данных SQLite: один файл, отдельный сервер не нужен.

Таблицы:
  users          — аккаунты и анкеты (демо-профили помечены is_demo)
  sessions       — входы: в cookie лежит случайный токен, тут — только его хэш
  parties        — пати (название, размер 2–10, открытая/закрытая, лидер)
  party_members  — кто в какой пати (user_id уникален: одна пати на человека)
  party_invites  — приглашения от пати и заявки в открытые пати
  party_listings — варианты жилья, которые кинули в пати; party_votes — голоса
  friends        — заявки в друзья
  messages       — все чаты: global, uni:<вуз>, party:<id>, dm:<a>:<b>
  reports        — жалобы на сообщения
  events, event_going — ивенты и кто идёт
  listings       — объявления, опубликованные пользователями
Путь к базе можно поменять переменной окружения KOSHUNA_DB.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("KOSHUNA_DB", ROOT / "data" / "koshuna.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE, password_hash TEXT,
    name TEXT NOT NULL, gender TEXT NOT NULL, age INTEGER NOT NULL, origin TEXT DEFAULT '',
    university TEXT NOT NULL, district TEXT,
    occupation TEXT DEFAULT 'study', hobbies TEXT DEFAULT '', payment TEXT DEFAULT 'parents', deposit_ok INTEGER DEFAULT 0,
    budget INTEGER NOT NULL, bedtime INTEGER NOT NULL, cleanliness INTEGER NOT NULL,
    smoking INTEGER NOT NULL, ok_with_smoking INTEGER NOT NULL, guests INTEGER NOT NULL, noise INTEGER NOT NULL,
    languages TEXT NOT NULL, interests TEXT NOT NULL,
    room_share_max INTEGER DEFAULT 2, transport TEXT DEFAULT 'transit',
    pref_gender TEXT DEFAULT 'any', pref_age_min INTEGER, pref_age_max INTEGER,
    zodiac TEXT DEFAULT '', avatar TEXT DEFAULT '{}', about TEXT DEFAULT '', telegram TEXT DEFAULT '',
    privacy_home TEXT DEFAULT 'friends',          -- кто видит мою пати и дом: all / friends / nobody
    verified INTEGER DEFAULT 0, is_moderator INTEGER DEFAULT 0, is_banned INTEGER DEFAULT 0, is_demo INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS parties (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT DEFAULT '',
    leader_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    size_max INTEGER NOT NULL, budget_pp INTEGER, university TEXT, district TEXT,
    is_open INTEGER DEFAULT 1, chosen_lid TEXT, is_demo INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS party_members (
    party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,   -- одна пати на человека
    joined_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS party_invites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                     -- invite (пати зовёт человека) / request (человек просится в пати)
    from_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    status TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(party_id, user_id, kind)
);
CREATE TABLE IF NOT EXISTS party_listings (
    party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE, lid TEXT NOT NULL,
    added_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (party_id, lid)
);
CREATE TABLE IF NOT EXISTS party_votes (
    party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE, lid TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, vote INTEGER NOT NULL,
    PRIMARY KEY (party_id, lid, user_id)
);
CREATE TABLE IF NOT EXISTS friends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    to_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(from_id, to_id)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body TEXT NOT NULL, attach_type TEXT, attach_id TEXT,
    flag TEXT, flag_score REAL, hidden INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS messages_channel ON messages(channel, id);
CREATE TABLE IF NOT EXISTS reports (
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (message_id, user_id)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL,   -- uni / nearby / global
    university TEXT, district TEXT, title TEXT NOT NULL, description TEXT DEFAULT '', category TEXT,
    starts_at TEXT NOT NULL, place TEXT DEFAULT '', lat REAL, lon REAL, capacity INTEGER,
    creator_id INTEGER REFERENCES users(id) ON DELETE CASCADE, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS event_going (
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (event_id, user_id)
);
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind TEXT DEFAULT 'apartment', district TEXT, lat REAL NOT NULL, lon REAL NOT NULL,
    rooms INTEGER NOT NULL, area REAL NOT NULL, floor INTEGER, total_floors INTEGER,
    renovation TEXT, furnished INTEGER, price INTEGER NOT NULL, description TEXT, contact TEXT, url TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

USER_FIELDS = ["name", "gender", "age", "origin", "university", "district", "occupation", "hobbies", "payment",
               "deposit_ok", "budget", "bedtime", "cleanliness", "smoking", "ok_with_smoking", "guests", "noise",
               "languages", "interests", "room_share_max", "transport", "pref_gender", "pref_age_min",
               "pref_age_max", "zodiac", "avatar", "about", "telegram", "privacy_home"]

PARTY_NAMES = ["Ала-Тоо Squad", "Тихие соседи", "Медики 24/7", "Джал Crew", "Хата у Манаса", "Ночные совы",
               "Футбольная пати", "Code & Chill", "Чистюли", "Горные козлы", "Asanbay Boys", "Кофе и конспекты",
               "Восток-5 Family", "Без драмы", "Студенты из Оша", "International House"]


@contextmanager
def connect():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def q(sql: str, args=(), one=False):
    """Короткий помощник: выполнить SELECT и вернуть словари."""
    with connect() as con:
        rows = [dict(r) for r in con.execute(sql, args).fetchall()]
    return (rows[0] if rows else None) if one else rows


def ex(sql: str, args=()) -> int:
    """Выполнить INSERT/UPDATE/DELETE. Возвращает id новой строки (для INSERT) или число изменённых строк."""
    with connect() as con:
        cur = con.execute(sql, args)
        return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount


def df(sql: str, args=()) -> pd.DataFrame:
    with connect() as con:
        return pd.read_sql(sql, con, params=args)


def random_avatar(rng) -> str:
    return json.dumps({"skin": int(rng.integers(5)), "hair": int(rng.integers(7)), "hairColor": int(rng.integers(6)),
                       "eyes": int(rng.integers(4)), "mouth": int(rng.integers(4)), "acc": int(rng.integers(5)),
                       "bg": int(rng.integers(6))})


def init(students_demo: pd.DataFrame):
    """Создаёт таблицы. Один раз загружает демо-профили и демо-пати, чтобы сайт не был пустым."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        con.executescript(SCHEMA)
        con.execute("BEGIN IMMEDIATE")  # блокируем базу: два процесса не начнут заполнять демо-данные одновременно
        if con.execute("SELECT COUNT(*) FROM users WHERE is_demo = 1").fetchone()[0]:
            return
        rng = np.random.default_rng(1)
        demo = students_demo.copy()
        demo["avatar"] = [random_avatar(rng) for _ in range(len(demo))]
        demo["about"], demo["telegram"], demo["privacy_home"] = "", "", "all"
        demo["pref_gender"], demo["pref_age_min"], demo["pref_age_max"] = "any", None, None
        cols = USER_FIELDS
        con.executemany(f"INSERT INTO users ({', '.join(cols)}, is_demo) VALUES ({', '.join('?' * len(cols))}, 1)",
                        [tuple(None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row)
                         for row in demo[cols].itertuples(index=False)])
        # демо-пати: группируем демо-профили одного вуза
        ids = pd.read_sql("SELECT id, university, budget FROM users WHERE is_demo = 1", con)
        taken = set()
        for k, name in enumerate(PARTY_NAMES):
            uni = rng.choice(ids.university.unique())
            pool = ids[(ids.university == uni) & ~ids.id.isin(taken)]
            size = int(rng.integers(2, 5))
            if len(pool) < size:
                continue
            members = pool.sample(size, random_state=k)
            size_max = int(min(10, size + rng.integers(1, 4)))
            cur = con.execute("INSERT INTO parties (name, description, leader_id, size_max, budget_pp, university, "
                              "is_open, is_demo) VALUES (?, ?, ?, ?, ?, ?, 1, 1)",
                              (name, "Демо-пати", int(members.id.iloc[0]), size_max, int(members.budget.mean()), uni))
            for uid in members.id:
                con.execute("INSERT INTO party_members (party_id, user_id) VALUES (?, ?)", (cur.lastrowid, int(uid)))
                taken.add(uid)
