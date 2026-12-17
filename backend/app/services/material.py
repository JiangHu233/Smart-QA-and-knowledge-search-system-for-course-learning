from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from sqlalchemy.orm import Session

from app.common.errors import not_implemented
from app.common.pagination import PageParams
from app.models.entities import User
from app.schemas.common import PageResponse
from app.schemas.material import MaterialRead


@dataclass(frozen=True)
class DownloadPayload:
    """Service 返回给路由的已鉴权文件信息；路由使用 FileResponse 输出。"""

    path: Path
    filename: str
    media_type: str


class MaterialService:
    """模块二：上传/列表/详情/下载/下架/恢复/重试与访问日志。

    关联：FR-10、FR-12～FR-14、FR-18、BR-06～BR-08、API-10～API-14、TC-06/08/11/12。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def upload(
        self,
        caller: User,
        course_id: int,
        title: str,
        description: str | None,
        original_filename: str,
        stream: BinaryIO,
    ) -> MaterialRead:
        """TODO(M2)：校验课程角色/扩展名/文件头/标题 trim+lower 唯一；流式写临时文件后原子落盘 UUID；插入 processing 记录；冲突/失败清理文件。"""
        not_implemented("M2 MaterialService.upload")

    def list_materials(
        self,
        caller: User,
        course_id: int,
        title_keyword: str | None,
        file_type: str | None,
        status_filter: str | None,
        page: PageParams,
    ) -> PageResponse[MaterialRead]:
        """TODO(M2)：学生仅 available；教师/助教可看全部并按 type/status 过滤；按 created_at DESC 分页。"""
        not_implemented("M2 MaterialService.list_materials")

    def get_material(self, caller: User, material_id: int) -> MaterialRead:
        """TODO(M2)：解析 material -> course，做 active 成员校验与学生 available 限制；成功 view 写访问日志。"""
        not_implemented("M2 MaterialService.get_material")

    def download(self, caller: User, material_id: int) -> DownloadPayload:
        """TODO(M2)：权限/状态同详情；文件存在性检查；成功 download 写访问日志后返回文件元信息。"""
        not_implemented("M2 MaterialService.download")

    def offline(self, caller: User, material_id: int) -> MaterialRead:
        """TODO(M2)：本课程 instructor/assistant；available/processing -> offlined 条件更新；重复下架幂等语义固定；处理中下架后 Worker 不得覆盖。"""
        not_implemented("M2 MaterialService.offline")

    def restore(self, caller: User, material_id: int) -> MaterialRead:
        """TODO(M2)：仅 offlined；索引缺失转 processing 重建，否则 available；校验文件存在；操作者仅本课程教师/助教。"""
        not_implemented("M2 MaterialService.restore")

    def retry(self, caller: User, material_id: int) -> MaterialRead:
        """TODO(M2)：本课程教师/助教；failed -> processing 条件更新（并发仅一个成功，其余 409）；重置 error_message/parse_started_at。"""
        not_implemented("M2 MaterialService.retry")
