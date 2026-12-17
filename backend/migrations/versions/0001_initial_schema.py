"""initial schema (v1.1 baseline)

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="student"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("role IN ('student','teacher','assistant','admin')", name="ck_users_role"),
        sa.CheckConstraint("status IN ('active','disabled')", name="ck_users_status"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "teacher_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected')", name="ck_teacher_app_status"
        ),
    )
    op.create_index("ix_teacher_app_status_created", "teacher_applications", ["status", "created_at"])
    op.execute(
        "CREATE UNIQUE INDEX ux_teacher_app_pending "
        "ON teacher_applications (user_id) WHERE status = 'pending'"
    )

    op.create_table(
        "courses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("owner_id", "code", name="uq_courses_owner_code"),
    )
    op.create_index("ix_courses_owner_id", "courses", ["owner_id"])

    op.create_table(
        "course_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("course_role", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("joined_at", sa.DateTime(), nullable=False),
        sa.Column("left_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "course_role IN ('instructor','assistant','student')", name="ck_members_role"
        ),
        sa.CheckConstraint("status IN ('active','left')", name="ck_members_status"),
        sa.UniqueConstraint("course_id", "user_id", name="uq_members_course_user"),
    )
    op.create_index("ix_members_user_status", "course_members", ["user_id", "status"])
    op.create_index("ix_members_course_status", "course_members", ["course_id", "status"])

    op.create_table(
        "invite_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("target_role", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "target_role IN ('student','assistant')", name="ck_invite_target_role"
        ),
        sa.CheckConstraint("status IN ('active','disabled')", name="ck_invite_status"),
        sa.CheckConstraint("used_count >= 0", name="ck_invite_used_count"),
        sa.UniqueConstraint("code", name="uq_invite_codes_code"),
    )
    op.create_index("ix_invite_codes_course_status", "invite_codes", ["course_id", "status"])

    op.create_table(
        "materials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("file_ext", sa.String(length=8), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="processing"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("parse_started_at", sa.DateTime(), nullable=True),
        sa.Column("indexed_at", sa.DateTime(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "file_ext IN ('pdf','docx','txt','md')", name="ck_materials_file_ext"
        ),
        sa.CheckConstraint(
            "status IN ('processing','available','failed','offlined')",
            name="ck_materials_status",
        ),
        sa.UniqueConstraint("stored_filename", name="uq_materials_stored_filename"),
    )
    op.create_index("ix_materials_course_status", "materials", ["course_id", "status"])
    op.create_index("ix_materials_course_created", "materials", ["course_id", "created_at"])
    op.create_index(
        "ix_materials_status_started", "materials", ["status", "parse_started_at"]
    )
    op.execute(
        "CREATE UNIQUE INDEX ux_materials_course_title "
        "ON materials (course_id, lower(trim(title)))"
    )

    op.create_table(
        "material_segments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "material_id",
            sa.Integer(),
            sa.ForeignKey("materials.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("kind IN ('title','body')", name="ck_segments_kind"),
        sa.CheckConstraint("char_count > 0", name="ck_segments_char_count"),
        sa.UniqueConstraint("material_id", "seq", name="uq_segments_material_seq"),
    )
    op.create_index("ix_segments_material", "material_segments", ["material_id"])

    op.create_table(
        "search_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("is_zero_result", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("result_count >= 0", name="ck_search_logs_result_count"),
        sa.CheckConstraint("latency_ms >= 0", name="ck_search_logs_latency_ms"),
    )
    op.create_index(
        "ix_search_logs_course_created", "search_logs", ["course_id", "created_at"]
    )
    op.create_index(
        "ix_search_logs_course_zero_created",
        "search_logs",
        ["course_id", "is_zero_result", "created_at"],
    )
    op.create_index("ix_search_logs_user_created", "search_logs", ["user_id", "created_at"])

    op.create_table(
        "material_access_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column(
            "material_id",
            sa.Integer(),
            sa.ForeignKey("materials.id"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("action IN ('view','download')", name="ck_access_logs_action"),
    )
    op.create_index(
        "ix_access_logs_course_created", "material_access_logs", ["course_id", "created_at"]
    )
    op.create_index(
        "ix_access_logs_material_created",
        "material_access_logs",
        ["material_id", "created_at"],
    )
    op.create_index(
        "ix_access_logs_user_created", "material_access_logs", ["user_id", "created_at"]
    )

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=True),
        sa.Column("detail_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_admin_audit_actor_created", "admin_audit_logs", ["actor_id", "created_at"])

    # 模块二在实现时只通过受控 SQL 写入/删除此虚表（无触发器）
    op.execute(
        "CREATE VIRTUAL TABLE material_fts USING fts5("
        "tokens, segment_id UNINDEXED, material_id UNINDEXED, course_id UNINDEXED, "
        "tokenize='unicode61 remove_diacritics 2')"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS material_fts")
    op.drop_table("admin_audit_logs")
    op.drop_table("material_access_logs")
    op.drop_table("search_logs")
    op.drop_table("material_segments")
    op.drop_index("ux_materials_course_title", table_name="materials")
    op.drop_table("materials")
    op.drop_table("invite_codes")
    op.drop_table("course_members")
    op.drop_table("courses")
    op.drop_index("ux_teacher_app_pending", table_name="teacher_applications")
    op.drop_table("teacher_applications")
    op.drop_table("users")
