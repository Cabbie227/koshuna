"""koshuna — веб-сервер (FastAPI).

Запуск:  uvicorn server.main:app --reload      Сайт: http://localhost:8000   API: http://localhost:8000/docs

Как устроено:
  server/state.py    — при старте обучает 6 ИИ-моделей (models/pipeline.py) и поднимает базу (SQLite или Postgres);
  server/routes/     — разделы API: accounts (аккаунты, люди), demo (демо-вход для жюри), parties (пати и жильё для пати),
                       social (друзья, чат пати, личка, модерация), listings (жильё, проверка);
  web/               — сам сайт: HTML + CSS + JavaScript, общается с сервером через /api.
"""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from server import notify
from server.routes import accounts, demo, life, listings, notifications, parties, posts, social

ROOT = Path(__file__).resolve().parents[1]

app = FastAPI(title="koshuna API", version="2.0")
for r in (accounts.router, demo.router, life.router, notifications.router, parties.router, posts.router, social.router,
          listings.router):
    app.include_router(r)


@app.middleware("http")
async def no_stale_frontend(request: Request, call_next):
    """Браузер всегда сверяет HTML/JS/CSS с сервером — после обновления никто не застрянет на старой версии."""
    response = await call_next(request)
    if not request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-cache"
    return response


posts.seed_demo_posts()  # лента «Ищу соседей» не пустая даже на свежей базе
life.seed_demo_life()    # статусы демо-пати, история соседства и отзывы демо-людей
notify.setup_webhook()  # если задан TELEGRAM_BOT_TOKEN — сообщаем Telegram адрес для сообщений боту


@app.get("/healthz")
def health():
    return {"ok": True}


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
