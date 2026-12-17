from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

from app.common.errors import not_implemented
from app.storage.base import SavedFile


class LocalStorage:
    """TODO(M2)：本地非公开目录 DATA_DIR/materials/{course_id}/{uuid}.{ext}。

    要求：分块流式写入临时文件 -> fsync/flush -> 原子 rename；异常删除临时文件；
    路径只由系统 UUID 生成，不使用用户原始文件名；path_for 做目录边界校验。
    """

    def __init__(self, root: Path) -> None:
        self.root = root

    def save_stream(self, course_id: int, stream: BinaryIO, ext: str) -> SavedFile:
        not_implemented("M2 LocalStorage.save_stream")

    def path_for(self, course_id: int, stored_filename: str) -> Path:
        not_implemented("M2 LocalStorage.path_for")

    def delete(self, course_id: int, stored_filename: str) -> None:
        not_implemented("M2 LocalStorage.delete")

    def exists(self, course_id: int, stored_filename: str) -> bool:
        not_implemented("M2 LocalStorage.exists")
