# ADR-11：智能问答语义召回（本地 embedding + SQLite 向量存储 + RRF 混合排序）

| 项目 | 内容 |
| --- | --- |
| 编号 / 标题 | ADR-11 / 课程内智能问答语义（向量）召回 |
| 状态 | 已采纳（2026-12-27 实现） |
| 关联 | ADR-10（未做/后续清单）、FR-23、BR-09、Q-09、ADR-04 |
| 背景 | ADR-10 的问答召回复用 FTS5 关键词检索，存在“换一种说法就搜不到”的问题（分词不命中即无召回）。本次按 ADR-10 后续清单引入语义检索，仅作用于智能问答的召回侧。 |

## 决策

1. **范围**：只改智能问答（`/qa`、`/qa/stream`）的召回；课程关键词检索接口 `/search` 保持 FTS5 纯关键词口径不变（FR-15/BR-09 是需求基线，不因本 ADR 变更）。
2. **模型**：本地推理 `fastembed` + `BAAI/bge-small-zh-v1.5`（512 维，ONNX CPU），不调用任何外部 embedding API（DeepSeek 无 embedding 接口；资料文本不出本机）。首次使用自动下载模型到 `EMBEDDING_CACHE_DIR`（默认 `data/embedding_cache`）；如 HuggingFace 不可达，设 `HF_ENDPOINT=https://hf-mirror.com`。
3. **存储**：新表 `material_embeddings`（`segment_id` 主键、`material_id`、`course_id`、`dim`、`model_name`、`embedding` BLOB float32 归一化向量、`created_at`），迁移 0002。向量与片段 1:1；`model_name` 变更时按模型名失效重算。
4. **写入时机**：Worker 发布片段事务**提交后**补写向量（嵌入失败仅告警，不阻塞资料发布、不影响 FTS5 可检索性）；存量资料用 `scripts/backfill_embeddings.py` 回填；下架/恢复沿用现有索引保留口径（向量保留，检索时按 `materials.status='available'` 过滤）。
5. **召回与融合**：问题文本加 bge 中文查询指令前缀后求向量；课程内 `available` 片段全量余弦（演示规模 ≤2 万片段可承受）；`QA_SEMANTIC_MIN_SCORE`（默认 0.30）过滤低相似；BM25 命中与语义命中按 **RRF（k=60）** 融合去重后作为问答上下文。
6. **降级**：`QA_SEMANTIC_ENABLED=false`（默认）、模型未下载、fastembed 不可用或课程内无向量时，自动退化为纯 BM25 召回，接口不报错、不改变既有错误口径。
7. **隐私**：embedding 全部本地计算；命中片段发送外部 LLM 的口径仍按 ADR-10（默认关闭、需显式配置）。

## 影响范围（含共享文件，PR 需标注）

- 共享文件：`app/models/entities.py`（新增 `MaterialEmbedding`）、`backend/pyproject.toml`（`fastembed` 运行时依赖）、`app/common/config.py`（`QA_SEMANTIC_*`、`EMBEDDING_*`）、`migrations/versions/0002_qa_semantic_and_logs.py`、`frontend/src/types/api.ts`。
- 新增：`app/search_engine/vector.py`（嵌入器单例 + 余弦召回 + RRF）、`backend/scripts/backfill_embeddings.py`（注：`app/scripts/` 归 M3，本脚本放 `backend/scripts/`）。
- 修改：`app/services/parsing.py`（发布后嵌入）、`app/services/qa.py`（混合召回）、`backend/.env.example`。

## 未做 / 后续

- ANN 索引（faiss/pgvector）：演示规模不需要，全量余弦即可；规模扩大另立 ADR。
- 检索页 `/search` 的语义化：需求基线未变，如需另立 ADR 并重开 BR-09。
- embedding 模型切换的自动重算：目前按 `model_name` 失效 + 手动回填。
