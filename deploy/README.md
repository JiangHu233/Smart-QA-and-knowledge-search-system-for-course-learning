# 部署说明（模块三 / TC-14）

本目录用于在**干净环境**从零部署并验证系统：前端静态页（Nginx）、后端 API、本地数据卷。最终验收必须使用本流程，不接受只在开发者本机的 `data/` 目录上演示。

## 1. 目录内容

| 文件 | 作用 |
| --- | --- |
| `docker-compose.yml` | 两个服务：`backend`（Uvicorn）、`frontend`（Nginx），一个数据卷 `course-materials-data` |
| `backend.Dockerfile` | 后端镜像：Python 3.12、非 root 用户、启动时自动迁移 |
| `frontend.Dockerfile` | 前端镜像：Node 构建 + Nginx 托管 |
| `entrypoint.sh` | 后端入口：检查 `JWT_SECRET` → `alembic upgrade head` →（可选）演示数据 → 启动 |
| `nginx.conf` | 静态页与 `/api/` 反向代理；`client_max_body_size 0`（UQ-02 不限上传大小） |
| `.env.example` | 环境变量样例，复制为 `.env` 后填写 |
| `backup.sh` / `restore.sh` | 备份与恢复脚本 |

## 2. 首次启动

```bash
# 0) 前置条件：已安装 Docker 与 Docker Compose 插件；8080 端口未被占用
docker --version && docker compose version

# 1) 准备配置（JWT_SECRET 必填）
cd deploy
cp .env.example .env
openssl rand -hex 32          # 把输出填写到 .env 的 JWT_SECRET
vi .env

# 2) 构建并启动
docker compose up -d --build

# 3) 查看状态与日志
docker compose ps
docker compose logs --tail=100 backend

# 4）（可选）创建合成演示账号；也可在 .env 中设置 SEED_DEMO=1 与 DEMO_PASSWORD 后启动时自动创建
DEMO_PASSWORD='******' docker compose exec -e DEMO_PASSWORD backend python -m app.scripts.seed_demo --with-sample-logs
```

浏览器访问 `http://<主机>:8080/`。

## 3. 部署验证清单（TC-14）

逐项执行并把命令与输出归档到 `evidence/S4/TC-14_部署与备份恢复记录_<日期>.md`。

- [ ] 干净环境启动：清空旧容器与数据卷后执行 `docker compose up -d --build` 成功（首次验证请先执行 `docker compose down -v`）。
- [ ] 健康检查：`curl -s http://127.0.0.1:8080/api/health` 返回数据库、FTS5、Worker 均正常。
- [ ] 缺少密钥时启动失败：临时清空 `JWT_SECRET` 后 `docker compose up backend`，容器应退出并在日志中提示“未配置 JWT_SECRET”，不应回退到默认密钥；验证后恢复。
- [ ] 主链路：登录 → 课程 → 上传资料 → 等待解析完成 → 课程检索 → 看板 → 学生检索明细。
- [ ] 上传与下载：上传一份 PDF 与一份 DOCX，均能在资料详情中查看并下载。
- [ ] 权限回归：学生访问看板得到 403；管理员可看全部课程统计，但访问资料列表与课程检索得到 403。
- [ ] Nginx 配置生效：`docker compose exec frontend grep client_max_body_size /etc/nginx/conf.d/default.conf` 输出 `client_max_body_size 0;`。
- [ ] 数据卷权限：`docker compose exec backend ls -ld /data /data/materials` 的属主为容器内的运行用户，上传后资料文件写入 `/data/materials`。
- [ ] 重启后数据保留：`docker compose restart backend` 后登录、资料、检索、看板数据仍在。

## 4. 备份与恢复演练（TC-14 / NFR-10）

```bash
cd deploy

# 备份（服务不停止，使用 SQLite 在线备份接口生成一致快照）
./backup.sh                      # 默认保存到 deploy/backups/<时间戳>/
./backup.sh /path/to/backup-dir  # 或指定目录

# 恢复（会覆盖当前数据卷；恢复前先确认备份目录）
docker compose down              # 停止所有服务
./restore.sh /path/to/backup-dir # 还原数据库与资料目录并启动后端
docker compose up -d             # 启动其余服务
```

恢复后逐项验证并记录结果：

- [ ] 健康检查正常（`/api/health`）。
- [ ] 登录成功（账号与密码哈希已随数据库恢复）。
- [ ] 课程内检索有结果（FTS 索引随数据库恢复）。
- [ ] 资料可下载（`materials.tgz` 已解压到 `/data/materials`，文件路径与数据库记录一致）。
- [ ] 看板数据与备份前一致。

## 5. 常见问题

| 现象 | 排查 |
| --- | --- |
| 后端容器反复重启 | `docker compose logs backend`：多半是未配置 `JWT_SECRET`、`APP_TIMEZONE` 无效或迁移失败 |
| 上传大文件失败 | 确认 Nginx 配置未被覆盖；确认浏览器未经过另一个有大小限制的代理 |
| 看板日期范围提示“最长 90 天” | 属于预期校验（BR-11），缩小日期范围 |
| 恢复后资料无法下载 | 确认恢复时同时还原了 `app.db` 与 `materials.tgz`，二者必须来自同一次备份 |

## 6. 待办清单

- [ ] 按 `backend/.env.example` 核对环境变量名（`DATABASE_URL`、`MATERIALS_DIR`、`JWT_SECRET` 等）。
- [ ] 确认前端 API 客户端的 `baseURL` 与 `nginx.conf` 的 `/api/` 转发规则一致。
- [ ] 确认 `backend/pyproject.toml` 支持以 `pip install .` 安装依赖，且 `alembic.ini` 位于后端根目录。
- [ ] 在干净环境完成第 3、4 节全部检查项并归档证据。
