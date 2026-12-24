# 后端镜像：Python 3.12 + 非 root 运行用户 + 启动时自动执行数据库迁移。
# 【ADAPT】依赖安装方式以 backend/pyproject.toml 为准（这里使用 `pip install .`）。
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

WORKDIR /app

COPY backend/pyproject.toml backend/README.md* ./
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY deploy/entrypoint.sh /entrypoint.sh

RUN pip install --no-cache-dir . && chmod +x /entrypoint.sh && mkdir -p /data && chown app:app /data

USER app

EXPOSE 8000

# 单进程：SQLite 写事务串行化，且后台 Worker 线程随应用启动（NFR-04），不要开启多 worker。
ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
