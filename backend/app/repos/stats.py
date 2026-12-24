"""模块三（M3）统计聚合的只读查询。BR-11/BR-12；API-17～API-20。

约定：
- 只读：本文件不写任何日志表；日志由 M2 的 repos/logs.py 写入。
- 时间：start_utc <= created_at < end_utc（半开区间，无时区 UTC），由 Service 换算后传入。
- 任何查询都必须带 course_id 过滤，防止跨课程数据泄漏。
"""
from datetime import datetime

from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from app.models.entities import Course, CourseMember, Material, MaterialAccessLog, SearchLog, User


class StatsRepository:
    def __init__(self, session: Session):
        self.session = session

    # ---------- 课程 ----------
    def course_exists(self, course_id: int) -> bool:
        stmt = select(Course.id).where(Course.id == course_id)
        return self.session.scalar(stmt) is not None

    # ---------- 资料统计（API-18） ----------
    def material_status_counts(self, course_id: int) -> dict[str, int]:
        stmt = (
            select(Material.status, func.count(Material.id))
            .where(Material.course_id == course_id)
            .group_by(Material.status)
        )
        return {status: int(count) for status, count in self.session.execute(stmt)}

    def material_file_type_counts(self, course_id: int) -> dict[str, int]:
        stmt = (
            select(Material.file_ext, func.count(Material.id))
            .where(Material.course_id == course_id)
            .group_by(Material.file_ext)
        )
        return {file_ext: int(count) for file_ext, count in self.session.execute(stmt)}

    def material_total_size(self, course_id: int) -> int:
        stmt = select(func.coalesce(func.sum(Material.size_bytes), 0)).where(Material.course_id == course_id)
        return int(self.session.scalar(stmt))

    def recent_materials(self, course_id: int, limit: int) -> list[Material]:
        stmt = (
            select(Material)
            .where(Material.course_id == course_id)
            .order_by(Material.created_at.desc(), Material.id.desc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    def access_action_counts(self, course_id: int, start_utc: datetime, end_utc: datetime) -> dict[str, int]:
        stmt = (
            select(MaterialAccessLog.action, func.count(MaterialAccessLog.id))
            .where(
                MaterialAccessLog.course_id == course_id,
                MaterialAccessLog.created_at >= start_utc,
                MaterialAccessLog.created_at < end_utc,
            )
            .group_by(MaterialAccessLog.action)
        )
        return {action: int(count) for action, count in self.session.execute(stmt)}

    # ---------- 检索统计（API-19 / API-17） ----------
    def query_stats(self, course_id: int, start_utc: datetime, end_utc: datetime) -> list[tuple[str, int, int]]:
        """按检索词聚合，返回 (query_text, 总次数, 零结果次数)，已按 次数 DESC, 检索词 ASC 排序。

        query_text 的归一化（去首尾空白、合并连续空白）由 M2 在写入时完成，这里直接分组。
        """
        zero = func.sum(case((SearchLog.is_zero_result == 1, 1), else_=0))
        stmt = (
            select(SearchLog.query_text, func.count(SearchLog.id), zero)
            .where(
                SearchLog.course_id == course_id,
                SearchLog.created_at >= start_utc,
                SearchLog.created_at < end_utc,
            )
            .group_by(SearchLog.query_text)
            .order_by(func.count(SearchLog.id).desc(), SearchLog.query_text.asc())
        )
        return [(str(q), int(c), int(z)) for q, c, z in self.session.execute(stmt)]

    def search_created_times(self, course_id: int, start_utc: datetime, end_utc: datetime) -> list[datetime]:
        stmt = select(SearchLog.created_at).where(
            SearchLog.course_id == course_id,
            SearchLog.created_at >= start_utc,
            SearchLog.created_at < end_utc,
        )
        return [row[0] for row in self.session.execute(stmt)]

    def search_log_page(
        self, course_id: int, start_utc: datetime, end_utc: datetime, offset: int, limit: int
    ) -> list[tuple[SearchLog, str]]:
        """学生检索明细：仅课程在读学生的记录，按 created_at DESC 稳定分页。"""
        students = self._active_student_ids(course_id)
        stmt = (
            select(SearchLog, User.username)
            .join(User, User.id == SearchLog.user_id)
            .where(
                SearchLog.course_id == course_id,
                SearchLog.created_at >= start_utc,
                SearchLog.created_at < end_utc,
                SearchLog.user_id.in_(students),
            )
            .order_by(SearchLog.created_at.desc(), SearchLog.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return [(log, str(username)) for log, username in self.session.execute(stmt)]

    def search_log_count(self, course_id: int, start_utc: datetime, end_utc: datetime) -> int:
        students = self._active_student_ids(course_id)
        stmt = (
            select(func.count(SearchLog.id))
            .where(
                SearchLog.course_id == course_id,
                SearchLog.created_at >= start_utc,
                SearchLog.created_at < end_utc,
                SearchLog.user_id.in_(students),
            )
        )
        return int(self.session.scalar(stmt))

    # ---------- 学习活跃度（API-20） ----------
    def _active_student_ids(self, course_id: int) -> Select:
        return select(CourseMember.user_id).where(
            CourseMember.course_id == course_id,
            CourseMember.course_role == "student",
            CourseMember.status == "active",
        )

    def student_search_times(self, course_id: int, start_utc: datetime, end_utc: datetime) -> list[tuple[int, datetime]]:
        stmt = (
            select(SearchLog.user_id, SearchLog.created_at)
            .where(
                SearchLog.course_id == course_id,
                SearchLog.created_at >= start_utc,
                SearchLog.created_at < end_utc,
                SearchLog.user_id.in_(self._active_student_ids(course_id)),
            )
        )
        return [(int(user_id), created_at) for user_id, created_at in self.session.execute(stmt)]

    def student_access_times(self, course_id: int, start_utc: datetime, end_utc: datetime) -> list[tuple[int, datetime]]:
        stmt = (
            select(MaterialAccessLog.user_id, MaterialAccessLog.created_at)
            .where(
                MaterialAccessLog.course_id == course_id,
                MaterialAccessLog.created_at >= start_utc,
                MaterialAccessLog.created_at < end_utc,
                MaterialAccessLog.user_id.in_(self._active_student_ids(course_id)),
            )
        )
        return [(int(user_id), created_at) for user_id, created_at in self.session.execute(stmt)]
