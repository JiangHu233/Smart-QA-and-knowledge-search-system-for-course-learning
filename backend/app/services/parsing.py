from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.errors import not_implemented


class ParsingService:
    """模块二：PDF/DOCX/TXT/MD 解析、切片、jieba 分词与 FTS5 索引提交。

    关联：FR-11、BR-07、ADR-04/06、SM-01、TC-06/07/11/13。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def process_next_pending(self) -> bool:
        """TODO(M2)：领取一条到期 processing 资料（parse_started_at 为空或超过 PARSE_TIMEOUT_SECONDS）并处理；无任务返回 False。"""
        not_implemented("M2 ParsingService.process_next_pending")

    def process_material(self, material_id: int) -> bool:
        """TODO(M2)：解析事务外执行；短事务内校验仍为 processing -> 清旧片段/索引 -> 写 title+body 片段与 FTS -> 置 available；异常置 failed 并清理；不记录文件内容。"""
        not_implemented("M2 ParsingService.process_material")
