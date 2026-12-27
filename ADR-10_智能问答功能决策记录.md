# ADR-10：智能问答（重开 ADR-09）—— 课程内检索增强问答

| 项目 | 内容 |
| --- | --- |
| 编号 / 标题 | ADR-10 / 课程内智能问答（RAG：FTS5 召回本课程资料 + 外部 LLM 生成） |
| 状态 | 已采纳（2026-12-24 实现） |
| 关联 | ADR-09（正式重开）、Q-09、FR-23 边界、EQ-04、BR-11、API-22 |
| 背景 | 系统名含“智能问答”，第一版按 ADR-09 明确不做问答、不引入大模型配置，仅保留 `SearchEngine`/`SearchHit` 作为后续上下文来源。现决定在**课程内检索页**旁增加“智能问答”入口，基于当前课程资料回答用户问题。 |

## 决策

1. **入口与形态**：在课程检索页 `/courses/:id/search` 的检索栏「检索」按钮旁增加「智能问答」按钮，点击弹出 `el-drawer` 抽屉面板；**不新增前端路由**。
2. **RAG 召回**：复用现有 `SqliteFtsSearchEngine.search()`（FTS5 + jieba，先 AND 后 OR），其 SQL 层已强制 `course_id` 且 `materials.status='available'`；取前 `LLM_MAX_CONTEXT_CHUNKS`（默认 6）个片段、总字符不超过 `LLM_MAX_CONTEXT_CHARS`（默认 4000）作为上下文。
3. **生成**：调用外部 **OpenAI 兼容** `/chat/completions`（`LLM_API_BASE` / `LLM_API_KEY` / `LLM_MODEL` / `LLM_TIMEOUT_SECONDS` / `LLM_TEMPERATURE`）；系统提示要求只依据给定资料、用 `[编号]` 标注依据、资料不足时明说。接口返回 `answer` 与 `citations`（`material_id/material_title/file_ext/segment_id/page_no/excerpt/score/created_at`）。
4. **无命中不编造**：检索无命中时不调用 LLM，返回 `answered=false` + 提示，`citations` 为空。
5. **接口与权限**：新增 `POST /api/v1/courses/{course_id}/qa`（API-22），权限 `require_course_roles("instructor","assistant","student")`，与检索一致；**不放开管理员查看资料内容**（`allow_admin=False`，符合 EQ-04）。
6. **默认关闭**：`LLM_ENABLED=false` 默认；未配置时返回 503 `QA_NOT_CONFIGURED`，不静默降级。
7. **不落库**：不新增数据库表；不写 `search_logs`（避免把问答计入检索统计，BR-11 口径不受污染）。后续如需问答审计/统计，另行迁移加表。
8. **错误口径**：上游超时 → 504 `QA_UPSTREAM_TIMEOUT`；上游失败/格式异常 → 502 `QA_UPSTREAM_ERROR`；均为可读中文，响应与日志不泄露 API key。

## 隐私与合规

- 命中的**本课程资料片段会发送到外部 LLM 服务**，因此默认关闭，需在后端 `.env` 显式配置 `LLM_ENABLED=true` 与 `LLM_API_KEY` 后才启用。
- 仅召回当前课程成员可访问的 `available` 资料；不发送其他课程/无权限资料。
- 管理员不会因该功能获得资料内容访问权限（不通过 `allow_admin`）。
- 请求与响应不含 API key；问题/回答原文不写入业务表。

## 影响范围

- 共享文件变更：`app/common/config.py`（新增 `LLM_*` 配置与 `llm_is_configured`）、`backend/pyproject.toml`（`httpx` 提为运行时依赖）、`app/api/router.py`（注册 qa 路由）、`frontend/src/types/api.ts`（`QaCitation`/`QaResponse`）。
- 新增文件：`app/schemas/qa.py`、`app/services/qa.py`、`app/api/qa.py`、`frontend/src/api/qa.ts`、`backend/tests/test_qa.py`。
- `.env.example` 增加 `LLM_*` 变量说明。

## 未做 / 后续

- 向量/语义检索（如需要可另立 ADR 选型 embedding 与向量存储）。
- 流式输出（SSE）、问答历史/审计表。
- 真实 LLM 端到端验证需在配置了 key 的环境执行；自动化测试使用 mock 的 LLM 调用。

## 后续进展

- 2026-12-27（dev-yc 分支）：实现「未做/后续」中的**流式输出（SSE）与多轮对话**（真实 DeepSeek key 环境端到端验证通过）：
  - 新增 `POST /api/v1/courses/{course_id}/qa/stream`：请求体在 `question` 外增加 `history`（多轮消息，服务端按 `LLM_MAX_HISTORY_MESSAGES=6` 截断；历史由前端会话持有，**不落库**，维持决策 7 的不新增表口径）。
  - SSE 帧序列：`meta`（`answered` 与引用列表）→ `delta*`（回答增量）→ `error?`（生成阶段 upstream 错误）→ `done`；校验/配置/召回在响应开始前完成，失败仍返回统一 JSON 错误体（422/503/403/401），沿用既有权限与错误码口径。
  - 原 `POST /qa` 非流式接口与响应结构保持不变；`tests/test_qa.py` 新增 5 例流式用例。
  - 前端：`frontend/src/api/qa.ts::streamCourseQa`（fetch + SSE 解析，401 清令牌与 `http.ts` 一致）；`CourseSearchView.vue` 抽屉改为对话式 UI（气泡、打字机光标、逐轮引用、清空对话；输入法组合中的 Enter 不触发发送）。
  - 问答历史/审计表仍未做（历史仅在浏览器会话内）；向量/语义检索仍未做，需另立 ADR。
- 2026-12-27（dev-yc 分支，同日后续）：上述两项已完成——见 ADR-11（语义召回：本地 fastembed + bge-small-zh + RRF 混合，默认关闭）与 ADR-12（`qa_logs` 问答历史表，修订本 ADR 决策 7 的“原文不落库”口径，仅本人可见）。
