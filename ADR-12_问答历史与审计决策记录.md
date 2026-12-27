# ADR-12：问答历史与审计落库

| 项目 | 内容 |
| --- | --- |
| 编号 / 标题 | ADR-12 / 智能问答历史记录（qa_logs 表） |
| 状态 | 已采纳（2026-12-27 实现） |
| 关联 | ADR-10（决策 7“不落库”部分修订）、BR-10/BR-12、FR-17（口径参照）、EQ-04/EQ-05 |
| 背景 | ADR-10 决策 7 曾明确“不新增数据库表、问题/回答原文不写入业务表”。多轮对话上线后需要跨会话回看问答历史，本次按 ADR-10“未做/后续”清单（问答历史/审计表）落库。 |

## 决策

1. **新表 `qa_logs`**（迁移 0002）：`id`、`course_id`、`user_id`、`question`、`answer`、`answered`（是否由 LLM 生成）、`citations_json`（引用列表 JSON）、`stream`（是否流式接口）、`created_at`；索引 `(user_id, created_at)`、`(course_id, created_at)`。**修订 ADR-10 决策 7**：问题/回答原文自此落库；其余口径（不写 `search_logs`、不污染 BR-11 统计）不变。
2. **写入时机**：非流式接口在响应组装完成后写；流式接口在流结束时写（中途出错时 `answer` 记已生成部分、`answered=false`）；客户端提前断开时写入已产出内容。写入失败仅记日志，不影响问答响应。
3. **可见性**：仅本人——`GET /api/v1/me/qa-history`（`created_at DESC` 分页），对齐 FR-17 检索历史模式；教师/管理员查看课程问答明细**本次不做**（涉及 EQ-04/EQ-05 权限口径，需要时另行评审）。
4. **保留策略**：与检索/访问日志一致（保留 365 天，第一版不做自动清理，UQ-09 口径）。
5. **前端**：问答抽屉内提供“历史记录”面板（本人最近问答，可再次查看引用）；不做独立路由页面，避免改共享路由表。

## 影响范围（含共享文件，PR 需标注）

- 共享文件：`app/models/entities.py`（新增 `QaLog`）、`migrations/versions/0002_qa_semantic_and_logs.py`、`frontend/src/types/api.ts`。
- 新增：`app/repos/qa_logs.py`、`app/schemas/qa.py` 扩展（`QaHistoryItem`）。
- 修改：`app/services/qa.py`（两条路径写入）、`app/api/qa.py`（历史路由）、前端 `api/qa.ts` 与问答抽屉。

## 未做 / 后续

- 教师/管理员课程级问答明细与统计（需评审 EQ-04/EQ-05 口径）。
- 历史记录删除/导出、自动清理任务。
