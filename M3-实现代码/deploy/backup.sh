#!/usr/bin/env bash
# 备份数据卷：用 SQLite 在线备份接口生成一致的数据库快照，并打包资料目录。服务无需停止。
# 用法：deploy/backup.sh [备份目录，默认 backups/<时间戳>]
set -euo pipefail

cd "$(dirname "$0")"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="${1:-backups/$STAMP}"
mkdir -p "$OUT"
OUT_ABS="$(cd "$OUT" && pwd)"

echo "[backup] 备份到 $OUT_ABS"
# SQLite backup API：即使有未完成的写事务，也能得到一致的数据库文件。
docker compose run --rm --no-deps -v "$OUT_ABS:/backup" backend \
  python -c "import sqlite3; src=sqlite3.connect('/data/app.db'); dst=sqlite3.connect('/backup/app.db'); src.backup(dst); dst.close(); src.close()"
# 资料文件目录
docker compose run --rm --no-deps -v "$OUT_ABS:/backup" backend \
  sh -c "tar -C /data -czf /backup/materials.tgz materials"
# 校验：数据库可打开且资料压缩包可列出
docker compose run --rm --no-deps -v "$OUT_ABS:/backup:ro" backend \
  python -c "import sqlite3, tarfile; c=sqlite3.connect('/backup/app.db'); print('integrity:', c.execute('PRAGMA integrity_check').fetchone()[0]); print('materials:', len(tarfile.open('/backup/materials.tgz').getnames()))"
echo "[backup] 完成：$OUT_ABS/app.db、$OUT_ABS/materials.tgz"
echo "[backup] 恢复方法：deploy/restore.sh $OUT_ABS"
