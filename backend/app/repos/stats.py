from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.errors import not_implemented


class StatsRepository:
    """模块三：看板聚合与学生检索明细的只读查询（不写日志表）。

    所有查询必须显式限定 course_id 与 [start_utc, end_utc) 半开区间；
    具体指标口径见 BR-11/BR-12 与《模块三_统计看板与交付实现指南》4.2。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def material_access_counts(self, course_id: int, start_utc, end_utc):
        """TODO(M3)：区间内 material_access_logs 按 action 统计 view/download 次数。"""
        not_implemented("M3 StatsRepository.material_access_counts")

    def aggregate_search_logs(self, course_id: int, start_utc, end_utc, top_n: int):
        """TODO(M3)：高频词/未命中词（query_text 归一化分组）+ 按日检索次数。"""
        not_implemented("M3 StatsRepository.aggregate_search_logs")

    def aggregate_activity(self, course_id: int, start_utc, end_utc):
        """TODO(M3)：课程 active student 的检索/访问去重活跃数、检索次数、按日趋势。"""
        not_implemented("M3 StatsRepository.aggregate_activity")

    def list_student_logs(
        self,
        course_id: int,
        start_utc,
        end_utc,
        offset: int,
        limit: int,
    ):
        """TODO(M3)：仅课程 active student 用户，关联 users.username，按时间倒序分页。"""
        not_implemented("M3 StatsRepository.list_student_logs")
