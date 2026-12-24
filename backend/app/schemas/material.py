from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

MaterialStatusLiteral = Literal["processing", "available", "failed", "offlined"]
FileExtLiteral = Literal["pdf", "docx", "txt", "md"]


class MaterialRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    title: str
    description: str | None = None
    original_filename: str
    file_ext: FileExtLiteral
    size_bytes: int
    uploaded_by: int
    status: MaterialStatusLiteral
    error_message: str | None = None
    parse_started_at: datetime | None = None
    indexed_at: datetime | None = None
    page_count: int | None = None
    created_at: datetime
    updated_at: datetime
