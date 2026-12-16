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
  listings       — объявления, опубликованные пользователями
  notifications  — уведомления (колокольчик на сайте); tg_links — привязка Telegram для уведомлений
  roommates      — кто с кем жил и сколько (основа для отзывов); reviews — отзывы о соседях
  posts          — лента «Ищу соседей»
Где лежит база:
  - по умолчанию SQLite-файл data/koshuna.db (путь меняется переменной KOSHUNA_DB) — для разработки и тестов;
  - если задана переменная DATABASE_URL — PostgreSQL (на Render: бесплатная база, данные не стираются
    при перезапуске сайта). Запросы в коде пишутся один раз в стиле SQLite, а этот модуль
    переводит их для Postgres: «?» → «%s», автоинкремент → SERIAL, время — тем же текстовым форматом.
"""
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("KOSHUNA_DB", ROOT / "data" / "koshuna.db"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")
PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))
# таблицы, у которых есть свой id (для них INSERT возвращает id новой строки)
ID_TABLES = {"users", "parties", "party_invites", "friends", "messages", "listings", "notifications", "posts", "reviews"}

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
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, params TEXT DEFAULT '{}', link TEXT DEFAULT '', is_read INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS notifications_user ON notifications(user_id, is_read);
CREATE TABLE IF NOT EXISTS tg_links (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    code TEXT UNIQUE NOT NULL, chat_id TEXT                -- chat_id появляется, когда человек нажал Start у бота
);
CREATE TABLE IF NOT EXISTS roommates (                   -- кто с кем жил: пара строк (a→b и b→a) на каждую пару
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mate_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    party_id INTEGER, party_name TEXT DEFAULT '', since TEXT NOT NULL, until TEXT,      -- until пусто — живут вместе сейчас
    marked TEXT          -- день, когда соседство отметили на сайте: от него считаем 14 дней для отзыва
);
CREATE INDEX IF NOT EXISTS roommates_user ON roommates(user_id, mate_id);
CREATE TABLE IF NOT EXISTS reviews (                     -- отзывы о соседе: пишут только те, кто жил с ним
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL, tags TEXT DEFAULT '', body TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (author_id, target_id)
);
CREATE TABLE IF NOT EXISTS posts (                       -- лента «Ищу соседей»: короткие запросы, живут 14 дней
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    party_id INTEGER REFERENCES parties(id) ON DELETE SET NULL,   -- запрос от имени пати («у нас свободно место»)
    body TEXT NOT NULL, flag TEXT, flag_score REAL, hidden INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS posts_created ON posts(created_at);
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


def _pg_schema(sql: str) -> str:
    return (sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
            .replace(" REAL", " DOUBLE PRECISION")
            .replace("TEXT DEFAULT CURRENT_TIMESTAMP",
                     "TEXT DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')"))


def _pg_sql(sql: str) -> str:
    """Запрос в стиле SQLite → Postgres: «%» экранируем, «?» → «%s», rowid → ctid."""
    return sql.replace("%", "%%").replace("?", "%s").replace("rowid", "ctid")


def _pg_args(args):
    # Postgres строже SQLite: True/False в INTEGER-колонку не положить, поэтому превращаем в 1/0
    return tuple(int(a) if isinstance(a, bool) else a for a in args)


@contextmanager
def connect():
    if PG:
        import psycopg
        from psycopg.rows import dict_row
        con = psycopg.connect(DATABASE_URL, row_factory=dict_row)
        try:
            yield con
            con.commit()
        finally:
            con.close()
        return
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _run(con, sql, args=()):
    return con.execute(_pg_sql(sql), _pg_args(args)) if PG else con.execute(sql, args)


def q(sql: str, args=(), one=False):
    """Короткий помощник: выполнить SELECT и вернуть словари."""
    with connect() as con:
        rows = [dict(r) for r in _run(con, sql, args).fetchall()]
    return (rows[0] if rows else None) if one else rows


def _insert_table(sql: str):
    m = re.match(r"\s*INSERT\s+INTO\s+(\w+)", sql, re.I)
    return m.group(1).lower() if m else None


def ex(sql: str, args=()) -> int:
    """Выполнить INSERT/UPDATE/DELETE. Возвращает id новой строки (для INSERT) или число изменённых строк."""
    table = _insert_table(sql)
    with connect() as con:
        if PG and table in ID_TABLES:
            row = _run(con, sql.rstrip().rstrip(";") + " RETURNING id", args).fetchone()
            return row["id"] if row else None
        cur = _run(con, sql, args)
        return cur.lastrowid if table and not PG else cur.rowcount


def many(sql: str, rows: list) -> None:
    """Вставить много строк одним соединением (для демо-данных при старте)."""
    if not rows:
        return
    with connect() as con:
        if PG:
            with con.cursor() as cur:
                cur.executemany(_pg_sql(sql), [_pg_args(r) for r in rows])
        else:
            con.executemany(sql, rows)


def df(sql: str, args=()) -> pd.DataFrame:
    with connect() as con:
        cur = _run(con, sql, args)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
    if PG:
        rows = [tuple(r[c] for c in cols) for r in rows]
    return pd.DataFrame.from_records([tuple(r) for r in rows], columns=cols)


def random_avatar(rng) -> str:
    return json.dumps({"skin": int(rng.integers(5)), "hair": int(rng.integers(7)), "hairColor": int(rng.integers(6)),
                       "eyes": int(rng.integers(4)), "mouth": int(rng.integers(4)), "acc": int(rng.integers(5)),
                       "bg": int(rng.integers(6))})


# Колонки, добавленные после первого запуска: на уже существующей базе дописываем их через ALTER TABLE
NEW_COLUMNS = {"parties": [("gender", "TEXT DEFAULT 'any'"),   # кто может жить в пати: any / м / ж
                           ("stage", "TEXT DEFAULT 'people'"),  # people — ищем соседей, home — ищем квартиру, living — живём
                           ("moved_in", "TEXT")],               # дата заезда (для счётчика «живём вместе N дней»)
               "roommates": [("party_id", "INTEGER"), ("marked", "TEXT")],
               "listings": [("address", "TEXT DEFAULT ''"), ("max_people", "INTEGER"),
                            ("utilities", "INTEGER DEFAULT 0"), ("deposit", "INTEGER DEFAULT 0")]}


def _migrate(con):
    for table, cols in NEW_COLUMNS.items():
        if PG:
            for name, typ in cols:
                con.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {typ}")
        else:
            have = {r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, typ in cols:
                if name not in have:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")


def init(students_demo: pd.DataFrame):
    """Создаёт таблицы. Один раз загружает демо-профили и демо-пати, чтобы сайт не был пустым."""
    if not PG:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        if PG:
            con.execute("SELECT pg_advisory_xact_lock(4242)")  # два процесса не начнут заполнять базу одновременно
            for stmt in _pg_schema(SCHEMA).split(";"):
                if stmt.strip():
                    con.execute(stmt)
        else:
            con.executescript(SCHEMA)
            con.execute("BEGIN IMMEDIATE")  # блокируем базу: два процесса не начнут заполнять демо-данные одновременно
        _migrate(con)
        if list(dict(_run(con, "SELECT COUNT(*) AS n FROM users WHERE is_demo = 1").fetchone()).values())[0]:
            return
        rng = np.random.default_rng(1)
        demo = students_demo.copy()
        demo["avatar"] = [random_avatar(rng) for _ in range(len(demo))]
        demo["about"], demo["telegram"], demo["privacy_home"] = "", "", "all"
        demo["pref_gender"], demo["pref_age_min"], demo["pref_age_max"] = "any", None, None
        cols = USER_FIELDS
        rows = [tuple(None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row)
                for row in demo[cols].itertuples(index=False)]
        sql = f"INSERT INTO users ({', '.join(cols)}, is_demo) VALUES ({', '.join('?' * len(cols))}, 1)"
        if PG:
            with con.cursor() as cur:
                cur.executemany(_pg_sql(sql), [_pg_args(r) for r in rows])
        else:
            con.executemany(sql, rows)
        # демо-пати: группируем демо-профили одного вуза
        ids = pd.DataFrame([dict(r) for r in _run(con, "SELECT id, university, budget FROM users WHERE is_demo = 1").fetchall()])
        taken = set()
        for k, name in enumerate(PARTY_NAMES):
            uni = rng.choice(ids.university.unique())
            pool = ids[(ids.university == uni) & ~ids.id.isin(taken)]
            size = int(rng.integers(2, 5))
            if len(pool) < size:
                continue
            members = pool.sample(size, random_state=k)
            size_max = int(min(10, size + rng.integers(1, 4)))
            sql = ("INSERT INTO parties (name, description, leader_id, size_max, budget_pp, university, "
                   "is_open, is_demo) VALUES (?, ?, ?, ?, ?, ?, 1, 1)")
            args = (name, "Демо-пати", int(members.id.iloc[0]), size_max, int(members.budget.mean()), str(uni))
            pid = _run(con, sql + " RETURNING id", args).fetchone()["id"] if PG else _run(con, sql, args).lastrowid
            for uid in members.id:
                _run(con, "INSERT INTO party_members (party_id, user_id) VALUES (?, ?)", (pid, int(uid)))
                taken.add(uid)
