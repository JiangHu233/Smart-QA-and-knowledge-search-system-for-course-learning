# 后端骨架（FastAPI + SQLAlchemy 2 + SQLite/FTS5）

对应架构基线 v1.1 与三份模块实现指南：[模块一：账号课程与权限](../模块一_账号课程与权限实现指南.md)、[模块二：资料解析与检索](../模块二_资料解析与检索实现指南.md)、[模块三：统计看板与交付](../模块三_统计看板与交付实现指南.md)。本目录只提供**可启动的共享内核 + 接口/服务/仓储/解析/检索占位**；业务规则由三个并行模块分别填充（搜索 `TODO(M1)`、`TODO(M2)`、`TODO(M3)`）。

## 目录与职责

```text
app/
  main.py                 # 应用工厂、lifespan（配置校验、FTS5 检查、Worker 启停）
  common/                 # 共享内核：config/database/errors/security/deps/pagination/logging/time
  models/                 # 共享 ORM 模型（三模块并行前冻结）
  schemas/                # Pydantic 请求/响应契约
  api/                    # 路由层（auth/admin/courses=M1；materials/search=M2；stats=M3；health=共享）
  services/               # 业务服务占位（实现入口）
  repos/                  # Repository 占位（只做查询/持久化）
  search_engine/          # SearchEngine 抽象 + SQLite FTS5 占位（M2）
  parsers/                # PDF/DOCX/TXT/MD 解析器占位（M2）
  storage/                # 本地文件存储占位（M2）
  worker/                 # 后台线程轮询骨架（M2 填充 tasks/parsing）
  scripts/                # seed_demo（M3）、process_pending（M2）
migrations/               # Alembic env + 0001 初始表结构（含表达式唯一索引/FTS5 虚表）
tests/                    # pytest 测试（当前仅 health 冒烟）
```

## 本地启动

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate；macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# 编辑 .env，至少填写 JWT_SECRET（随机强密钥）
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

验证：

```bash
curl http://localhost:8000/health
curl http://localhost:8000/docs
pytest
```

当前 `/health` 可直接工作；其余业务接口在模块实现前调用服务占位会返回 `501 NOT_IMPLEMENTED`，这是骨架的预期行为。

## 共享约定（实现前先读）

1. **分层**：Router 只做 HTTP 适配；Service 负责事务、权限对象校验、业务规则；Repository 只访问数据库；不得在路由里写 SQL 或业务逻辑。
2. **事务**：`Session` 不自动提交；Service 内写操作显式 `commit`，冲突/异常 `rollback`；邀请码加入、教师审核、解析提交等必须在同一事务内保持一致。
3. **权限**：除注册/登录/健康检查外均需 `get_current_user`；课程资源用 `require_course_roles(...)`，资料/日志等资源必须先解析所属 `course_id` 再校验，防跨课程 IDOR。
4. **时间**：数据库统一存无时区 UTC（`common.time.utcnow()`）；统计自然日边界按 `APP_TIMEZONE`（Asia/Shanghai）换算。
5. **错误**：业务失败抛 `AppError(code, message, status_code)`；不要返回堆栈/SQL/路径；不记录密码、令牌、文件内容。
6. **骨架标记**：`TODO(M1/M2/M3)` 对应三模块；`not_implemented(...)` 必须在实现时删除。
7. **禁止**：修改已冻结的模型字段/约束需先更新基线文档并登记变更；不得引入问答/大模型 API；不得绕过权限或写死测试数据。
