from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol


@dataclass(frozen=True)
class SavedFile:
    stored_filename: str
    size_bytes: int
    path: Path


class Storage(Protocol):
    """文件存储抽象（ADR-05）；后续可替换对象存储实现。"""

    def save_stream(self, course_id: int, stream: BinaryIO, ext: str) -> SavedFile:
        """流式写入并返回系统生成的 UUID 文件名与字节数；失败清理临时文件。"""
        ...

    def path_for(self, course_id: int, stored_filename: str) -> Path:
        """返回受控路径；必须校验 stored_filename 不包含路径分隔符/穿越。"""
        ...

    def delete(self, course_id: int, stored_filename: str) -> None:
        ...

    def exists(self, course_id: int, stored_filename: str) -> bool:
        ...
