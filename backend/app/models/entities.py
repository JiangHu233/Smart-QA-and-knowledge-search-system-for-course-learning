from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.common.time import utcnow
from app.models.base import Base

# ---------------------------------------------------------------------------
# 共享数据模型（三模块并行前冻结）
# 注意：
# 1) 时间统一存无时区 UTC（common.time.utcnow）；展示/统计时按 Asia/Shanghai 换算。
# 2) 表达式唯一索引 ux_materials_course_title 与 FTS5 虚表在 Alembic 迁移中创建。
# 3) 所有应用层写操作必须显式 commit/rollback；Session 不自动提交。
# ---------------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('student','teacher','assistant','admin')", name="ck_users_role"),
        CheckConstraint("status IN ('active','disabled')", name="ck_users_status"),
        UniqueConstraint("username", name="uq_users_username"),
        UniqueConstraint("email", name="uq_users_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="student")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class TeacherApplication(Base):
    __tablename__ = "teacher_applications"
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected')", name="ck_teacher_app_status"),
        Index("ix_teacher_app_status_created", "status", "created_at"),
        # SQLite 部分唯一索引，禁止同一用户同时存在多条 pending 申请
        Index(
            "ux_teacher_app_pending",
            "user_id",
            unique=True,
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("owner_id", "code", name="uq_courses_owner_code"),
        Index("ix_courses_owner_id", "owner_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class CourseMember(Base):
    __tablename__ = "course_members"
    __table_args__ = (
        CheckConstraint(
            "course_role IN ('instructor','assistant','student')", name="ck_members_role"
        ),
        CheckConstraint("status IN ('active','left')", name="ck_members_status"),
        UniqueConstraint("course_id", "user_id", name="uq_members_course_user"),
        Index("ix_members_user_status", "user_id", "status"),
        Index("ix_members_course_status", "course_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    course_role: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    joined_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    left_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InviteCode(Base):
    __tablename__ = "invite_codes"
    __table_args__ = (
        CheckConstraint("target_role IN ('student','assistant')", name="ck_invite_target_role"),
        CheckConstraint("status IN ('active','disabled')", name="ck_invite_status"),
        CheckConstraint("used_count >= 0", name="ck_invite_used_count"),
        UniqueConstraint("code", name="uq_invite_codes_code"),
        Index("ix_invite_codes_course_status", "course_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    target_role: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (
        CheckConstraint("file_ext IN ('pdf','docx','txt','md')", name="ck_materials_file_ext"),
        CheckConstraint(
            "status IN ('processing','available','failed','offlined')",
            name="ck_materials_status",
        ),
        UniqueConstraint("stored_filename", name="uq_materials_stored_filename"),
        Index("ix_materials_course_status", "course_id", "status"),
        Index("ix_materials_course_created", "course_id", "created_at"),
        Index("ix_materials_status_started", "status", "parse_started_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_ext: Mapped[str] = mapped_column(String(8), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="processing")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    parse_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class MaterialSegment(Base):
    __tablename__ = "material_segments"
    __table_args__ = (
        CheckConstraint("kind IN ('title','body')", name="ck_segments_kind"),
        CheckConstraint("char_count > 0", name="ck_segments_char_count"),
        UniqueConstraint("material_id", "seq", name="uq_segments_material_seq"),
        Index("ix_segments_material", "material_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    material_id: Mapped[int] = mapped_column(
        ForeignKey("materials.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)


class SearchLog(Base):
    __tablename__ = "search_logs"
    __table_args__ = (
        CheckConstraint("result_count >= 0", name="ck_search_logs_result_count"),
        CheckConstraint("latency_ms >= 0", name="ck_search_logs_latency_ms"),
        Index("ix_search_logs_course_created", "course_id", "created_at"),
        Index("ix_search_logs_course_zero_created", "course_id", "is_zero_result", "created_at"),
        Index("ix_search_logs_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    result_count: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    is_zero_result: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class MaterialAccessLog(Base):
    __tablename__ = "material_access_logs"
    __table_args__ = (
        CheckConstraint("action IN ('view','download')", name="ck_access_logs_action"),
        Index("ix_access_logs_course_created", "course_id", "created_at"),
        Index("ix_access_logs_material_created", "material_id", "created_at"),
        Index("ix_access_logs_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    __table_args__ = (Index("ix_admin_audit_actor_created", "actor_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class MaterialEmbedding(Base):
    """资料片段向量（ADR-11）：与 material_segments 1:1，float32 归一化后以 BLOB 存储。"""

    __tablename__ = "material_embeddings"
    __table_args__ = (
        Index("ix_embeddings_course", "course_id"),
        Index("ix_embeddings_material", "material_id"),
    )

    segment_id: Mapped[int] = mapped_column(
        ForeignKey("material_segments.id", ondelete="CASCADE"), primary_key=True
    )
    material_id: Mapped[int] = mapped_column(
        ForeignKey("materials.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    dim: Mapped[int] = mapped_column(Integer, nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class QaLog(Base):
    """问答历史（ADR-12）：问题/回答原文落库，仅本人可见历史。"""

    __tablename__ = "qa_logs"
    __table_args__ = (
        CheckConstraint("answer != '' OR answered = 0", name="ck_qa_logs_answer"),
        Index("ix_qa_logs_user_created", "user_id", "created_at"),
        Index("ix_qa_logs_course_created", "course_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    answered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    citations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    stream: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
