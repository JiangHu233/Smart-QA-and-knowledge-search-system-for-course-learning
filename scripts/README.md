# 模块一 独立启动与自测说明（M1: 账号、课程与权限域）

在模块二/模块三合并之前，用本目录的启动器可以单独把 M1 的后端 + 前端跑起来，
用于演示链与页面交互自测。M2/M3 接口尚未实现，凡「资料/检索/看板」入口点击后
返回 `501 NOT_IMPLEMENTED` 属预期，不影响 M1 主链。

## 一键启动

在**仓库根目录**执行：

```bash
python scripts/run_m1_demo.py
```

Windows 也可直接：

```powershell
backend\.venv\Scripts\python.exe scripts\run_m1_demo.py
```

脚本会自动完成：

1. 若 `backend/.env` 不存在 → 生成含随机 `JWT_SECRET` 的开发配置；
2. 在 `backend/` 执行 `alembic upgrade head`（首次建表，含表达式索引与 FTS5 虚表）；
3. 启动后端 `uvicorn`（`http://localhost:8000`）；
4. 启动前端 `Vite`（`http://localhost:5173`，已代理 `/api` → `:8000`）；
5. `Ctrl+C` 同时停止两个子进程。

启动后访问：

| 入口 | 地址 |
| --- | --- |
| 前端页面 | <http://localhost:5173> |
| 后端接口文档 | <http://localhost:8000/docs> |
| 健康检查 | <http://localhost:8000/health> |

端口可用环境变量覆盖：`M1_API_PORT`、`M1_WEB_PORT`。

## 手工启动（等价命令）

```bash
# 后端
cd backend
cp .env.example .env        # 然后将 JWT_SECRET 填为随机值
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000

# 前端（另开一个终端）
cd frontend
npm install                 # 首次
npm run dev
```

## S1 演示链（页面自测步骤）

1. **注册**：`/register` 注册一个学生账号（用户名≥3 位，密码≥8 位且含字母与数字）。
2. **登录**：`/login` 用新账号登录，成功后进入「我的课程」。
3. **教师申请（可选）**：学生登录后 `/teacher-apply` 提交申请（同账号只能有一条 pending）。
4. **管理员审核**：需要先有管理员账号——用 API 创建：
   ```bash
   # 先用普通账号登录拿到 token，再用管理员 token 调用（首个管理员建议直接写库或用下方脚本）
   ```
   见下方「创建管理员账号」。
5. **建课**：以教师/管理员登录 →「我的课程」→「创建课程」（`POST /courses`）→ 进入课程详情。
6. **邀请码**：课程详情 →「邀请码管理」→ 生成学生/助教邀请码，查看计算状态与 `used_count`（不限次数），可复制。
7. **学生加入**：退出登录 → 用学生账号登录 →「我的课程」→「加入课程」输入邀请码 → 出现在「成员管理」列表。
8. **成员管理**：教师进入「成员管理」可添加助教、重新批准已退出学生、移除成员；学生可在课程详情「退出课程」。

## 创建管理员账号

注册接口只创建学生。要体验管理端，可直接写库创建一个管理员（开发用）：

```bash
backend/.venv/Scripts/python.exe -c "import os; os.environ.setdefault('JWT_SECRET','dev'); \
import sys; sys.path.insert(0,'backend'); \
from app.common.database import SessionLocal; \
from app.common.security import hash_password; \
from app.repos.auth import UserRepository; \
db=SessionLocal(); repo=UserRepository(db); \
u=repo.create(username='admin', email='admin@example.com', password_hash=hash_password('Admin12345'), role='admin'); \
db.commit(); print('admin / Admin12345 created, id=', u.id)"
```

（在 `backend/` 目录下执行时直接省略 `sys.path` 那一段即可。）

## 重新开始（清库）

演示数据存在 `backend/data/app.db`（已在 `.gitignore` 中忽略）。需要重置时删除该文件再重新启动即可：

```bash
rm -rf backend/data
```

## 自动化自测

后端接口层自测（TC-01～TC-05、M1 相关 TC-10/11/12）：

```bash
cd backend && .venv/Scripts/python.exe -m pytest -q
```

前端类型检查与构建：

```bash
cd frontend && npm run type-check && npm run build
```

## 智能问答配置（重开 ADR-09，默认关闭）

课程检索页「检索」按钮旁的「智能问答」使用后端 FTS5 召回本课程资料片段 + 外部 OpenAI 兼容 LLM 生成。
默认不启用，未配置时接口返回 `503 QA_NOT_CONFIGURED`。启用需在 `backend/.env` 增加（变量见 `.env.example`）：

```env
LLM_ENABLED=true
LLM_API_BASE=https://api.openai.com/v1   # 任意 OpenAI 兼容服务，如 DeepSeek/通义
LLM_API_KEY=你的key
LLM_MODEL=gpt-4o-mini
```

注意：启用后，命中的本课程资料片段会发送到该 LLM 服务；请确认资料/数据合规后再开启。

