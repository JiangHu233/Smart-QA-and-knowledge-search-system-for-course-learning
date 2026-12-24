from __future__ import annotations

import os
import re
import shutil
import uuid
from pathlib import Path
from typing import BinaryIO

from app.common.errors import AppError
from app.storage.base import SavedFile

# stored_filename 由系统生成：32 位小写十六进制 + 受支持的扩展名（FR-10、TC-12）
_STORED_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(pdf|docx|txt|md)$")

# 流式写盘分块大小（约 1MB）；不设应用层上传大小上限（UQ-02）
_CHUNK_SIZE = 1024 * 1024


class LocalStorage:
    """本地非公开目录存储：DATA_DIR/materials/{course_id}/{uuid}.{ext}。

    要求（ADR-05、BR-06、TC-12）：
    - 分块流式写入同目录临时文件 -> flush/fsync -> os.replace 原子重命名；
    - 任何异常删除临时文件，向上抛可映射为 500 的 AppError；
    - stored_filename 只由系统 UUID 生成，用户原文件名不参与路径；
    - path_for/exists/delete 复用文件名校验 + 目录边界校验，防路径穿越。
    """

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    # ------------------------------------------------------------------
    def _course_dir(self, course_id: int) -> Path:
        if not isinstance(course_id, int) or course_id <= 0:
            raise AppError("MATERIAL_PATH_INVALID", "资料存储路径不合法", 400)
        return self.root / "materials" / str(course_id)

    def save_stream(self, course_id: int, stream: BinaryIO, ext: str) -> SavedFile:
        ext = (ext or "").lower()
        if ext not in {"pdf", "docx", "txt", "md"}:
            raise AppError("MATERIAL_TYPE_UNSUPPORTED", "仅支持 PDF/DOCX/TXT/MD 格式", 415)

        course_dir = self._course_dir(course_id)
        stored_filename = f"{uuid.uuid4().hex}.{ext}"
        final_path = course_dir / stored_filename
        # 临时文件与最终文件同目录，保证 os.replace 为同盘原子操作
        tmp_path = course_dir / f"{uuid.uuid4().hex}.part"

        try:
            course_dir.mkdir(parents=True, exist_ok=True)
            size_bytes = 0
            with open(tmp_path, "wb") as target:
                while True:
                    chunk = stream.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    target.write(chunk)
                    size_bytes += len(chunk)
                target.flush()
                os.fsync(target.fileno())
            os.replace(tmp_path, final_path)
        except AppError:
            self._cleanup(tmp_path)
            raise
        except OSError as exc:
            self._cleanup(tmp_path)
            raise AppError("MATERIAL_SAVE_FAILED", "文件保存失败，请稍后重试", 500) from exc
        except Exception as exc:
            self._cleanup(tmp_path)
            raise AppError("MATERIAL_SAVE_FAILED", "文件保存失败，请稍后重试", 500) from exc

        if size_bytes == 0:
            # 空文件直接删除（TC-12：空文件判失败）
            self._cleanup(final_path)
            raise AppError("MATERIAL_FILE_EMPTY", "上传文件内容为空", 415)

        return SavedFile(
            stored_filename=stored_filename, size_bytes=size_bytes, path=final_path
        )

    def path_for(self, course_id: int, stored_filename: str) -> Path:
        """返回受控路径；文件名不符合系统格式或越界时拒绝（防路径穿越）。"""
        if not stored_filename or not _STORED_NAME_RE.match(stored_filename):
            raise AppError("MATERIAL_PATH_INVALID", "资料文件名不合法", 500)
        course_dir = self._course_dir(course_id)
        path = (course_dir / stored_filename).resolve()
        try:
            path.relative_to(course_dir.resolve())
        except ValueError as exc:
            raise AppError("MATERIAL_PATH_INVALID", "资料文件路径越界", 500) from exc
        return path

    def exists(self, course_id: int, stored_filename: str) -> bool:
        return self.path_for(course_id, stored_filename).is_file()

    def delete(self, course_id: int, stored_filename: str) -> None:
        """删除受控路径下的文件；文件不存在时静默忽略（回滚清理场景）。"""
        path = self.path_for(course_id, stored_filename)
        try:
            if path.is_file():
                path.unlink()
        except OSError as exc:
            raise AppError("MATERIAL_DELETE_FAILED", "文件删除失败", 500) from exc

    def remove_dir(self, course_id: int) -> None:
        """测试/运维辅助：清理整个课程目录（不受 path_for 约束）。"""
        course_dir = self._course_dir(course_id)
        shutil.rmtree(course_dir, ignore_errors=True)

    @staticmethod
    def _cleanup(path: Path) -> None:
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            # 清理失败不影响主流程；临时目录可由运维脚本回收
            pass
