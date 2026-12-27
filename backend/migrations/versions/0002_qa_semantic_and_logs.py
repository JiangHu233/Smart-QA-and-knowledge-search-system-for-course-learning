"""qa semantic embeddings and qa history logs (ADR-11/ADR-12)

Revision ID: 0002_qa_semantic_and_logs
Revises: 0001_initial_schema
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_qa_semantic_and_logs"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "material_embeddings",
        sa.Column("segment_id", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("dim", sa.Integer(), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("embedding", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["segment_id"], ["material_segments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"]),
        sa.PrimaryKeyConstraint("segment_id"),
    )
    op.create_index("ix_embeddings_course", "material_embeddings", ["course_id"])
    op.create_index("ix_embeddings_material", "material_embeddings", ["material_id"])

    op.create_table(
        "qa_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("answered", sa.Boolean(), nullable=False),
        sa.Column("citations_json", sa.Text(), nullable=False),
        sa.Column("stream", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("answer != '' OR answered = 0", name="ck_qa_logs_answer"),
    )
    op.create_index("ix_qa_logs_user_created", "qa_logs", ["user_id", "created_at"])
    op.create_index("ix_qa_logs_course_created", "qa_logs", ["course_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_qa_logs_course_created", table_name="qa_logs")
    op.drop_index("ix_qa_logs_user_created", table_name="qa_logs")
    op.drop_table("qa_logs")
    op.drop_index("ix_embeddings_material", table_name="material_embeddings")
    op.drop_index("ix_embeddings_course", table_name="material_embeddings")
    op.drop_table("material_embeddings")
