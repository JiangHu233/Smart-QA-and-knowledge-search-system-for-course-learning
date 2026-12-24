from __future__ import annotations

import codecs
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.errors import AppError
from app.common.logging import get_logger
from app.common.pagination import PageParams
from app.common.time import utcnow
from app.models.entities import Material, User
from app.repos.materials import (
    MaterialAccessLogRepository,
    MaterialRepository,
    MaterialSegmentRepository,
)
from app.schemas.common import PageResponse
from app.search_engine.sqlite_fts import SqliteFtsSearchEngine
from app.storage.local import LocalStorage

logger = get_logger(__name__)

_ALLOWED_EXTS = ("pdf", "docx", "txt", "md")
_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "md": "text/markdown",
}
# 流式校验文本文件时的读取分块
_CHUNK_SIZE = 1024 * 1024
INSTRUCTOR_ROLES = ("instructor", "assistant")
MEMBER_ROLES = ("instructor", "assistant", "student")


@dataclass(frozen=True)
class DownloadPayload:
    """Service 返回给路由的已鉴权文件信息；路由使用 FileResponse 输出。"""

    path: Path
    filename: str
    media_type: str


def sanitize_original_filename(name: str) -> str:
    """原文件名仅用于展示：去路径、去控制字符、截断长度（不参与存储路径）。"""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(ch for ch in name if ord(ch) >= 0x20 and ord(ch) != 0x7F)
    cleaned = cleaned.strip().strip(".").strip()
    return cleaned[:255] or "unnamed"


class MaterialService:
    """模块二：上传/列表/详情/下载/下架/恢复/重试与访问日志。

    关联：FR-10、FR-12～FR-14、FR-18、BR-06～BR-08、API-10～API-14、TC-06/08/11/12。
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = MaterialRepository(db)
        self.segment_repo = MaterialSegmentRepository(db)
        self.access_repo = MaterialAccessLogRepository(db)
        self.storage = LocalStorage(get_settings().data_dir)
        self.engine = SqliteFtsSearchEngine(db)

    # ------------------------------------------------------------------
    # 上传（FR-10、BR-06、API-10、TC-06/TC-12）
    # ------------------------------------------------------------------
    def upload(
        self,
        caller: User,
        course_id: int,
        title: str,
        description: str | None,
        original_filename: str,
        stream: BinaryIO,
    ) -> Material:
        self._ensure_course_role(caller, course_id, INSTRUCTOR_ROLES)

        title = (title or "").strip()
        if not title:
            raise AppError("VALIDATION_ERROR", "资料标题不能为空", 400)
        if len(title) > 255:
            raise AppError("VALIDATION_ERROR", "资料标题不能超过 255 个字符", 400)

        ext = Path(original_filename or "").suffix.lower().lstrip(".")
        if ext not in _ALLOWED_EXTS:
            raise AppError("MATERIAL_TYPE_UNSUPPORTED", "仅支持 PDF/DOCX/TXT/MD 格式", 415)

        # 标题查重：同课程 lower(trim(title))；并发冲突由表达式唯一索引兜底
        if self.repo.title_exists(course_id, title):
            raise AppError(
                "MATERIAL_TITLE_EXISTS",
                "该课程已存在同名资料（忽略大小写与首尾空格）",
                409,
            )

        # 流式落盘（分块写临时文件 -> 原子重命名），不读入内存整文件、不设大小上限（UQ-02）
        saved = self.storage.save_stream(course_id, stream, ext)

        try:
            self._validate_file_head(saved.path, ext)
        except AppError:
            self.storage.delete(course_id, saved.stored_filename)
            raise

        material = Material(
            course_id=course_id,
            title=title,
            description=(description or "").strip() or None,
            original_filename=sanitize_original_filename(original_filename),
            stored_filename=saved.stored_filename,
            file_ext=ext,
            size_bytes=saved.size_bytes,
            uploaded_by=caller.id,
            status="processing",
        )
        try:
            self.db.add(material)
            self.db.commit()
        except IntegrityError as exc:
            # 并发同名上传：唯一索引兜底（先查后写仍可能竞争）
            self.db.rollback()
            self.storage.delete(course_id, saved.stored_filename)
            raise AppError(
                "MATERIAL_TITLE_EXISTS",
                "该课程已存在同名资料（忽略大小写与首尾空格）",
                409,
            ) from exc
        except Exception as exc:  # noqa: BLE001 - 数据库写入失败同样清理文件
            self.db.rollback()
            self.storage.delete(course_id, saved.stored_filename)
            logger.exception("资料记录写入失败 course_id=%s", course_id)
            raise AppError("MATERIAL_SAVE_FAILED", "资料保存失败，请稍后重试", 500) from exc

        logger.info(
            "资料已上传并进入处理队列 material_id=%s course_id=%s size_bytes=%s",
            material.id,
            course_id,
            saved.size_bytes,
        )
        return material

    # ------------------------------------------------------------------
    def _validate_file_head(self, path: Path, ext: str) -> None:
        """文件头校验：不接受伪装扩展名（TC-12）。细节不外泄，统一 415。"""
        if ext == "pdf":
            with open(path, "rb") as handle:
                head = handle.read(5)
            if head != b"%PDF-":
                raise AppError("MATERIAL_FILE_INVALID", "文件内容与扩展名不符", 415)
        elif ext == "docx":
            try:
                with zipfile.ZipFile(path) as bundle:
                    if "word/document.xml" not in bundle.namelist():
                        raise AppError("MATERIAL_FILE_INVALID", "文件内容与扩展名不符", 415)
            except zipfile.BadZipFile as exc:
                raise AppError("MATERIAL_FILE_INVALID", "文件内容与扩展名不符", 415) from exc
        else:  # txt / md
            with open(path, "rb") as handle:
                head = handle.read(64 * 1024)
            if b"\x00" in head:
                raise AppError("MATERIAL_TEXT_INVALID", "文本包含无法处理的二进制字符", 415)
            if not (self._decodable(path, "utf-8-sig") or self._decodable(path, "gb18030")):
                raise AppError("MATERIAL_TEXT_INVALID", "仅支持 UTF-8/GB18030 编码文本", 415)

    @staticmethod
    def _decodable(path: Path, encoding: str) -> bool:
        """增量解码整文件校验（避免一次性读入内存；分块安全处理多字节边界）。"""
        decoder = codecs.getincrementaldecoder(encoding)()
        try:
            with open(path, "rb") as handle:
                while True:
                    chunk = handle.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    decoder.decode(chunk, False)
                decoder.decode(b"", True)
        except UnicodeDecodeError:
            return False
        return True

    # ------------------------------------------------------------------
    # 列表（FR-12、API-11）
    # ------------------------------------------------------------------
    def list_materials(
        self,
        caller: User,
        course_id: int,
        title_keyword: str | None,
        file_type: str | None,
        status_filter: str | None,
        page: PageParams,
    ) -> PageResponse[Material]:
        role = self._ensure_course_role(caller, course_id, MEMBER_ROLES)
        if role == "student":
            # 学生仅可见 available（忽略客户端传入的状态过滤）
            status_filter = "available"

        title_pattern = None
        if title_keyword:
            keyword = title_keyword.strip()
            if keyword:
                escaped = (
                    keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                )
                title_pattern = f"%{escaped}%"

        items, total = self.repo.find_page(
            course_id,
            status_filter,
            file_type,
            title_pattern,
            page.offset,
            page.page_size,
        )
        return PageResponse(
            items=items, total=total, page=page.page, page_size=page.page_size
        )

    # ------------------------------------------------------------------
    # 详情/下载（FR-12、FR-18、API-11/12）
    # ------------------------------------------------------------------
    def get_material(self, caller: User, material_id: int) -> Material:
        material = self._load_with_permission(caller, material_id, MEMBER_ROLES)
        self.access_repo.add(material.course_id, material.id, caller.id, "view")
        self.db.commit()
        return material

    def download(self, caller: User, material_id: int) -> DownloadPayload:
        material = self._load_with_permission(caller, material_id, MEMBER_ROLES)
        if not self.storage.exists(material.course_id, material.stored_filename):
            # 文件缺失不记成功日志（FR-18、TC-08）
            raise AppError("MATERIAL_FILE_MISSING", "资料文件不存在", 404)
        self.access_repo.add(material.course_id, material.id, caller.id, "download")
        self.db.commit()
        return DownloadPayload(
            path=self.storage.path_for(material.course_id, material.stored_filename),
            filename=material.original_filename,
            media_type=_MEDIA_TYPES.get(material.file_ext, "application/octet-stream"),
        )

    # ------------------------------------------------------------------
    # 下架/恢复/重试（FR-13/FR-14、BR-07/BR-08、API-13/14）
    # ------------------------------------------------------------------
    def offline(self, caller: User, material_id: int) -> Material:
        material = self._load_with_permission(caller, material_id, INSTRUCTOR_ROLES)
        if material.status == "offlined":
            return material  # 重复下架幂等：返回当前记录

        now = utcnow()
        rowcount = self.repo.conditional_status_update(
            material.id,
            material.course_id,
            ("available", "processing"),
            "offlined",
            extra_values={"updated_at": now},
        )
        if rowcount == 0:
            self.db.rollback()
            self.db.expire_all()  # expire_on_commit=False：回滚后强制刷新缓存
            current = self.repo.get(material.id)
            if current is not None and current.status == "offlined":
                return current  # 并发下架：幂等
            raise AppError("MATERIAL_STATUS_CONFLICT", "当前状态的资料不能下架", 409)
        self.db.commit()
        self.db.expire_all()
        refreshed = self.repo.get(material.id)
        logger.info("资料已下架 material_id=%s operator_id=%s", material_id, caller.id)
        return refreshed if refreshed is not None else material

    def restore(self, caller: User, material_id: int) -> Material:
        material = self._load_with_permission(caller, material_id, INSTRUCTOR_ROLES)
        if material.status != "offlined":
            raise AppError("MATERIAL_NOT_OFFLINED", "仅已下架的资料可恢复", 409)
        if not self.storage.exists(material.course_id, material.stored_filename):
            raise AppError("MATERIAL_FILE_MISSING", "原文件缺失，无法恢复", 409)

        now = utcnow()
        segments = self.segment_repo.count_by_material(material.id)
        index_rows = self.engine.count_index_rows(material.id)
        if segments > 0 and index_rows > 0:
            # 片段与索引完整：直接置 available（下架未清理片段/索引）
            rowcount = self.repo.conditional_status_update(
                material.id,
                material.course_id,
                ("offlined",),
                "available",
                extra_values={"updated_at": now},
            )
            target = "available"
        else:
            # 索引缺失：置回 processing 重新排队重建，避免“available 但搜不到”
            rowcount = self.repo.conditional_status_update(
                material.id,
                material.course_id,
                ("offlined",),
                "processing",
                extra_values={
                    "parse_started_at": None,
                    "error_message": None,
                    "updated_at": now,
                },
            )
            target = "processing"

        if rowcount == 0:
            self.db.rollback()
            self.db.expire_all()
            current = self.repo.get(material.id)
            if current is not None and current.status != "offlined":
                return current  # 并发恢复：返回当前状态
            raise AppError("MATERIAL_STATUS_CONFLICT", "资料状态已变化，恢复失败", 409)
        self.db.commit()
        self.db.expire_all()
        refreshed = self.repo.get(material.id)
        logger.info(
            "资料恢复 material_id=%s target=%s operator_id=%s", material_id, target, caller.id
        )
        return refreshed if refreshed is not None else material

    def retry(self, caller: User, material_id: int) -> Material:
        material = self._load_with_permission(caller, material_id, INSTRUCTOR_ROLES)
        now = utcnow()
        rowcount = self.repo.conditional_status_update(
            material.id,
            material.course_id,
            ("failed",),
            "processing",
            extra_values={
                "error_message": None,
                "parse_started_at": None,
                "updated_at": now,
            },
        )
        if rowcount == 0:
            self.db.rollback()
            raise AppError("MATERIAL_NOT_RETRYABLE", "资料不是失败状态，无法重试", 409)
        self.db.commit()
        self.db.expire_all()
        refreshed = self.repo.get(material.id)
        logger.info("失败资料已重新排队 material_id=%s operator_id=%s", material_id, caller.id)
        return refreshed if refreshed is not None else material

    # ------------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------------
    def _load_with_permission(
        self, caller: User, material_id: int, roles: tuple[str, ...]
    ) -> Material:
        """先解析所属课程，再校验成员关系（防跨课程 IDOR）；学生仅 available。"""
        material = self.repo.get(material_id)
        if material is None:
            raise AppError("MATERIAL_NOT_FOUND", "资料不存在", 404)

        role = self._ensure_course_role(caller, material.course_id, roles)
        if role == "student" and material.status != "available":
            # 学生访问 processing/failed/offlined 资料一律拒绝，不泄露内容
            raise AppError("MATERIAL_NOT_AVAILABLE", "资料当前不可访问", 403)
        return material

    def _ensure_course_role(
        self, caller: User, course_id: int, roles: tuple[str, ...]
    ) -> str:
        role = self.repo.member_course_role(course_id, caller.id)
        if role is None:
            raise AppError("COURSE_NOT_MEMBER", "你不是该课程成员", 403)
        if role not in roles:
            raise AppError("COURSE_ROLE_FORBIDDEN", "课程角色无权执行该操作", 403)
        return role
