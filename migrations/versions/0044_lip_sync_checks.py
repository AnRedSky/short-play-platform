"""S6·AUD-12：口型校验单按集提交、按次留档，未通过的结论阻断该集成片。

Revision ID: 0044_lip_sync_checks
Revises: 0043_output_source_quality
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0044_lip_sync_checks"
down_revision: str | None = "0043_output_source_quality"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lip_sync_checks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("episode_number", sa.Integer(), nullable=False),
        sa.Column("submission_no", sa.Integer(), nullable=False),
        sa.Column("subtitle_track_id", sa.UUID(), nullable=True),
        sa.Column("subtitle_version", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="待校验"),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("offset_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "failed_shots",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("conclusion_source", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("submitted_by", sa.UUID(), nullable=True),
        sa.Column("concluded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subtitle_track_id"], ["subtitle_tracks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "episode_number",
            "submission_no",
            name="uq_lip_sync_checks_submission",
        ),
    )
    op.create_index("ix_lip_sync_checks_project_id", "lip_sync_checks", ["project_id"])
    op.create_index("ix_lip_sync_checks_episode_number", "lip_sync_checks", ["episode_number"])
    op.create_index("ix_lip_sync_checks_status", "lip_sync_checks", ["status"])


def downgrade() -> None:
    op.drop_index("ix_lip_sync_checks_status", table_name="lip_sync_checks")
    op.drop_index("ix_lip_sync_checks_episode_number", table_name="lip_sync_checks")
    op.drop_index("ix_lip_sync_checks_project_id", table_name="lip_sync_checks")
    op.drop_table("lip_sync_checks")
