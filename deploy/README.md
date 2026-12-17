# 部署骨架（单机 Docker Compose）

> 模块三负责按 TC-14 在干净环境验证本目录并回填证据；当前为待验证骨架。

## 启动

```bash
cd deploy
cp .env.example .env
# 编辑 .env，填写 JWT_SECRET（如 python -c "import secrets; print(secrets.token_urlsafe(48))"）
docker compose up -d --build
```

- 前端：`http://localhost:8080`
- 健康检查：`http://localhost:8080/health`（Nginx 转发到后端 `/health`）
- 数据持久化：仓库根目录 `data/app.db` 与 `data/materials/`（通过 compose 挂载到容器 `/app/data`）
- backend 仅启动 1 个 uvicorn worker（SQLite + 进程内解析线程约束，ADR-03/06/10）
- Nginx `client_max_body_size 0` 对应“上传不设应用层大小上限”，需监控磁盘容量

## 初始化演示数据（模块三实现 seed_demo 后）

```bash
docker compose exec backend sh -c "python -m app.scripts.seed_demo --password '<演示密码>'"
```

脚本不得把明文密码写入日志/文档/代码。

## 备份与恢复（TC-14）

```bash
# 备份：停服后复制数据库与资料目录，或使用 sqlite3 .backup 在线备份一致快照
docker compose stop backend
cp -r ../data ../data-backup-$(date +%Y%m%d%H%M%S)
docker compose start backend

# 恢复：停服 -> 用备份替换 data -> 启动 -> 验证登录、检索、下载
```

## 当前待模块三补全

- [ ] 干净环境从零 `docker compose up -d --build` 冒烟并记录输出
- [ ] `.env` 缺失 `JWT_SECRET` 拒绝启动验证
- [ ] 数据卷权限、Nginx 代理、上传大文件与下载链路验证
- [ ] 备份/恢复演练记录写入 `evidence/`
