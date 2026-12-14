# koshuna: один контейнер — API + сайт + модели. Модели обучаются при старте (~10 секунд).
FROM python:3.11-slim

# Hugging Face Spaces запускает контейнер от пользователя с id 1000 — заводим его,
# чтобы у сервера были права писать базу SQLite (data/koshuna.db)
RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt
COPY --chown=user . .

# Hugging Face Spaces ждёт порт 7860; Render/Railway передают свой через $PORT
ENV PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "uvicorn server.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
