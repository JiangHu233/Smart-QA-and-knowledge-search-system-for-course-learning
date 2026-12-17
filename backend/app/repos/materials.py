from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.errors import not_implemented


class MaterialRepository:
    """TODO(M2)：资料 CRUD 条件更新（状态机/Worker 领取/重试）与唯一标题冲突捕获。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def claim_next_processing(self, now, stale_before):
        not_implemented("M2 MaterialRepository.claim_next_processing")

    def conditional_status_update(self, material_id: int, from_statuses: tuple[str, ...], to_status: str):
        not_implemented("M2 MaterialRepository.conditional_status_update")


class MaterialSegmentRepository:
    """TODO(M2)：按 material_id 替换/删除片段，事务内与 FTS 同步。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def delete_by_material(self, material_id: int) -> None:
        not_implemented("M2 MaterialSegmentRepository.delete_by_material")


class MaterialAccessLogRepository:
    """TODO(M2)：写入 view/download 成功访问日志。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, course_id: int, material_id: int, user_id: int, action: str) -> None:
        not_implemented("M2 MaterialAccessLogRepository.add")
