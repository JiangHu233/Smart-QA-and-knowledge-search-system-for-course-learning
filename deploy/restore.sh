#!/usr/bin/env bash
# 从备份恢复：停止后端 → 还原数据库与资料目录 → 重新启动。恢复会覆盖当前数据卷，请先确认备份目录正确。
# 用法：deploy/restore.sh <备份目录>
set -euo pipefail

cd "$(dirname "$0")"
BACKUP="${1:?用法：deploy/restore.sh <备份目录>}"
BACKUP_ABS="$(cd "$BACKUP" && pwd)"
[ -f "$BACKUP_ABS/app.db" ] && [ -f "$BACKUP_ABS/materials.tgz" ] || { echo "备份目录缺少 app.db 或 materials.tgz：$BACKUP_ABS" >&2; exit 1; }

echo "[restore] 停止后端"
docker compose stop backend

echo "[restore] 还原数据卷（覆盖现有数据）"
docker compose run --rm --no-deps -v "$BACKUP_ABS:/backup:ro" backend \
  sh -c "cp /backup/app.db /data/app.db.restoring && rm -f /data/app.db /data/app.db-wal /data/app.db-shm && mv /data/app.db.restoring /data/app.db && rm -rf /data/materials && tar -C /data -xzf /backup/materials.tgz"

echo "[restore] 启动后端并检查健康状态"
docker compose up -d --wait backend
echo "[restore] 完成。请按 deploy/README.md 的“备份恢复演练”逐项验证登录、检索、下载与索引。"
