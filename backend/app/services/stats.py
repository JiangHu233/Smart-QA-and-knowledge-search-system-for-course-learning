from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.common.errors import not_implemented
from app.common.pagination import PageParams
from app.models.entities import User
from app.schemas.common import PageResponse
from app.schemas.search import SearchLogItem
from app.schemas.stats import (
    ActivityStatsResponse,
    MaterialStatsResponse,
    SearchStatsResponse,
)


class StatsService:
    """模块三：看板聚合与学生检索明细。

    关联：FR-19～FR-22、BR-11/BR-12、ADR-08、API-17～API-20、TC-09/10/15。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def material_stats(
        self,
        caller: User,
        course_id: int,
        start_date: date | None,
        end_date: date | None,
        recent_limit: int = 5,
    ) -> MaterialStatsResponse:
        """TODO(M3)：日期默认近 30 天/最长 90 天（Asia/Shanghai 转 UTC 边界）；当前资料按状态/类型/大小聚合；区间 view/download 次数；最近上传列表。"""
        not_implemented("M3 StatsService.material_stats")

    def search_stats(
        self,
        caller: User,
        course_id: int,
        start_date: date | None,
        end_date: date | None,
        top_n: int = 10,
    ) -> SearchStatsResponse:
        """TODO(M3)：按原始查询归一分组（trim+合并连续空白）统计高频词、result_count=0 未命中词、按自然日检索趋势。"""
        not_implemented("M3 StatsService.search_stats")

    def activity_stats(
        self,
        caller: User,
        course_id: int,
        start_date: date | None,
        end_date: date | None,
    ) -> ActivityStatsResponse:
        """TODO(M3)：仅课程角色 student 的检索/资料访问；活跃学生去重；人均=检索次数/活跃学生（分母 0 为 0）；按日活跃趋势。"""
        not_implemented("M3 StatsService.activity_stats")

    def list_search_logs(
        self,
        caller: User,
        course_id: int,
        start_date: date | None,
        end_date: date | None,
        page: PageParams,
    ) -> PageResponse[SearchLogItem]:
        """TODO(M3)：仅课程 student 用户检索记录，关联用户名，日期范围+分页；本课程教师/助教或管理员（所有课程）可访。"""
        not_implemented("M3 StatsService.list_search_logs")
