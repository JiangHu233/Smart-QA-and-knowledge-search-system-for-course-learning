FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY backend/pyproject.toml backend/README.md ./
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./

RUN pip install --no-cache-dir . \
    && mkdir -p /app/data/materials

EXPOSE 8000

# 单 worker：避免多进程写 SQLite 与重复启动解析线程（ADR-03/06/10）
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"]
