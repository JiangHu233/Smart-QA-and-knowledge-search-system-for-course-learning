#!/usr/bin/env bash
# 后端容器入口：检查必填配置 → 执行数据库迁移 →（可选）写入演示数据 → 启动服务。
set -euo pipefail

if [ -z "${JWT_SECRET:-}" ]; then
  echo "启动失败：未配置 JWT_SECRET。请复制 deploy/.env.example 为 deploy/.env 并填写后再启动。" >&2
  exit 1
fi

echo "[entrypoint] 执行数据库迁移 alembic upgrade head"
cd /app && alembic upgrade head

# 仅当 SEED_DEMO=1 且提供了 DEMO_PASSWORD 时创建演示数据（全部为合成数据）。
if [ "${SEED_DEMO:-0}" = "1" ]; then
  if [ -z "${DEMO_PASSWORD:-}" ]; then
    echo "启动失败：SEED_DEMO=1 时必须同时提供 DEMO_PASSWORD。" >&2
    exit 1
  fi
  echo "[entrypoint] 写入合成演示数据（密码不输出）"
  python -m app.scripts.seed_demo --with-sample-logs
fi

exec "$@"
