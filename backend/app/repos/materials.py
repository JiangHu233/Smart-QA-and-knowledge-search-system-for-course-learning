from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.models.entities import CourseMember, Material, MaterialSegment


class MaterialRepository:
    """资料状态机条件更新、Worker 领取与列表查询（FR-10～FR-14、BR-06～BR-08）。

    并发正确性依赖条件更新（UPDATE ... WHERE status=...）+ 数据库唯一约束（3.3 节）。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    def get(self, material_id: int) -> Material | None:
        return self.db.get(Material, material_id)

    def get_fresh(self, material_id: int) -> Material | None:
        """绕过 identity map 缓存强制回读（expire_on_commit=False 时，
        条件更新/其他连接提交后的状态复检必须取最新行）。"""
        stmt = (
            select(Material)
            .where(Material.id == material_id)
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def title_exists(self, course_id: int, title: str) -> bool:
        """同课程 lower(trim(title)) 查重（与表达式唯一索引口径一致）。"""
        normalized = func.lower(func.trim(Material.title))
        stmt = select(Material.id).where(
            Material.course_id == course_id,
            normalized == title.strip().lower(),
        )
        return self.db.execute(stmt).first() is not None

    def claim_candidates(self, stale_before: datetime, limit: int = 10) -> list[int]:
        """待处理资料候选：processing 且未领取或领取超时（Worker 崩溃/超时恢复，NFR-04）。"""
        stmt = (
            select(Material.id)
            .where(
                Material.status == "processing",
                or_(
                    Material.parse_started_at.is_(None),
                    Material.parse_started_at < stale_before,
                ),
            )
            .order_by(Material.created_at)
            .limit(limit)
        )
        rows = self.db.execute(stmt).all()
        return [int(row[0]) for row in rows]

    def mark_claimed(self, material_id: int, now: datetime, stale_before: datetime) -> bool:
        """领取：条件更新置 parse_started_at；受影响行数=1 才算领取成功。"""
        stmt = (
            update(Material)
            .where(
                Material.id == material_id,
                Material.status == "processing",
                or_(
                    Material.parse_started_at.is_(None),
                    Material.parse_started_at < stale_before,
                ),
            )
            .values(parse_started_at=now)
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def conditional_status_update(
        self,
        material_id: int,
        course_id: int,
        from_statuses: tuple[str, ...],
        to_status: str,
        extra_values: dict | None = None,
    ) -> int:
        """状态机条件更新；返回受影响行数（0 表示状态已被并发修改）。"""
        values: dict = {"status": to_status}
        if extra_values:
            values.update(extra_values)
        stmt = (
            update(Material)
            .where(
                Material.id == material_id,
                Material.course_id == course_id,
                Material.status.in_(from_statuses),
            )
            .values(**values)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def find_page(
        self,
        course_id: int,
        status: str | None,
        file_type: str | None,
        title_keyword_pattern: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Material], int]:
        """列表查询：created_at DESC 稳定排序 + 分页（FR-12）。"""
        conditions = [Material.course_id == course_id]
        if status:
            conditions.append(Material.status == status)
        if file_type:
            conditions.append(Material.file_ext == file_type)
        if title_keyword_pattern is not None:
            conditions.append(Material.title.ilike(title_keyword_pattern, escape="\\"))

        total = int(
            self.db.execute(
                select(func.count()).select_from(Material).where(*conditions)
            ).scalar()
            or 0
        )
        rows = self.db.execute(
            select(Material)
            .where(*conditions)
            .order_by(Material.created_at.desc(), Material.id.desc())
            .offset(offset)
            .limit(limit)
        ).scalars().all()
        return list(rows), total

    def member_course_role(self, course_id: int, user_id: int) -> str | None:
        """查询 active 成员角色；非成员返回 None（BR-05、防跨课程 IDOR）。"""
        row = self.db.execute(
            select(CourseMember.course_role).where(
                CourseMember.course_id == course_id,
                CourseMember.user_id == user_id,
                CourseMember.status == "active",
            )
        ).first()
        return str(row[0]) if row else None


class MaterialSegmentRepository:
    """片段替换/删除/计数；与 FTS 索引操作由服务保证同事务（BR-07）。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, segment: MaterialSegment) -> None:
        self.db.add(segment)

    def delete_by_material(self, material_id: int) -> None:
        self.db.execute(
            MaterialSegment.__table__.delete().where(
                MaterialSegment.material_id == material_id
            )
        )

    def count_by_material(self, material_id: int) -> int:
        return int(
            self.db.execute(
                select(func.count())
                .select_from(MaterialSegment)
                .where(MaterialSegment.material_id == material_id)
            ).scalar()
            or 0
        )


class MaterialAccessLogRepository:
    """成功 view/download 访问日志写入（FR-18；失败/被拒不写）。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, course_id: int, material_id: int, user_id: int, action: str) -> None:
        from app.common.time import utcnow
        from app.models.entities import MaterialAccessLog

        self.db.add(
            MaterialAccessLog(
                course_id=course_id,
                material_id=material_id,
                user_id=user_id,
                action=action,
                created_at=utcnow(),
            )
        )
