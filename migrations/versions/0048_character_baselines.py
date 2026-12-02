"""S7·SBD-11：角色视觉基线表与基线到集的引用表。

Revision ID: 0048_character_baselines
Revises: 0047_output_variants
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048_character_baselines"
down_revision: str | None = "0047_output_variants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "character_visual_baselines",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("character_id", sa.UUID(), nullable=False),
        sa.Column("baseline_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("character_version_id", sa.UUID(), nullable=True),
        sa.Column("asset_id", sa.UUID(), nullable=True),
        sa.Column("checksum", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("appearance", sa.Text(), nullable=False, server_default=""),
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("reference_key", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="生效"),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["character_version_id"], ["character_versions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "character_id", "baseline_version", name="uq_visual_baselines_character_version"
        ),
    )
    op.create_index(
        "ix_character_visual_baselines_project_id", "character_visual_baselines", ["project_id"]
    )
    op.create_index(
        "ix_character_visual_baselines_character_id", "character_visual_baselines", ["character_id"]
    )
    op.create_index(
        "ix_character_visual_baselines_status", "character_visual_baselines", ["status"]
    )

    op.create_table(
        "character_baseline_links",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("baseline_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("character_id", sa.UUID(), nullable=False),
        sa.Column("episode_number", sa.Integer(), nullable=False),
        sa.Column("shot_id", sa.UUID(), nullable=True),
        sa.Column("asset_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="待核"),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["baseline_id"], ["character_visual_baselines.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shot_id"], ["shots.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "baseline_id", "episode_number", name="uq_baseline_links_baseline_episode"
        ),
    )
    op.create_index(
        "ix_character_baseline_links_baseline_id", "character_baseline_links", ["baseline_id"]
    )
    op.create_index(
        "ix_character_baseline_links_project_id", "character_baseline_links", ["project_id"]
    )
    op.create_index(
        "ix_character_baseline_links_character_id", "character_baseline_links", ["character_id"]
    )
    op.create_index("ix_character_baseline_links_status", "character_baseline_links", ["status"])


def downgrade() -> None:
    op.drop_index("ix_character_baseline_links_status", table_name="character_baseline_links")
    op.drop_index("ix_character_baseline_links_character_id", table_name="character_baseline_links")
    op.drop_index("ix_character_baseline_links_project_id", table_name="character_baseline_links")
    op.drop_index("ix_character_baseline_links_baseline_id", table_name="character_baseline_links")
    op.drop_table("character_baseline_links")
    op.drop_index("ix_character_visual_baselines_status", table_name="character_visual_baselines")
    op.drop_index(
        "ix_character_visual_baselines_character_id", table_name="character_visual_baselines"
    )
    op.drop_index(
        "ix_character_visual_baselines_project_id", table_name="character_visual_baselines"
    )
    op.drop_table("character_visual_baselines")
