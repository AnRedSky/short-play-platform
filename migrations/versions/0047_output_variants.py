"""S7·CUT-12：成片多规格产物表。

Revision ID: 0047_output_variants
Revises: 0046_asset_favorites
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047_output_variants"
down_revision: str | None = "0046_asset_favorites"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "episode_output_variants",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("output_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("episode_number", sa.Integer(), nullable=False),
        sa.Column("profile_code", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="variant"),
        sa.Column("width", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("height", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fps", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("bitrate_kbps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("asset_id", sa.UUID(), nullable=False),
        sa.Column("storage_key", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("checksum", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="已产出"),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["output_id"], ["episode_outputs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "output_id", "profile_code", name="uq_episode_output_variants_output_profile"
        ),
    )
    op.create_index(
        "ix_episode_output_variants_output_id", "episode_output_variants", ["output_id"]
    )
    op.create_index(
        "ix_episode_output_variants_project_id", "episode_output_variants", ["project_id"]
    )
    op.create_index(
        "ix_episode_output_variants_profile_code", "episode_output_variants", ["profile_code"]
    )


def downgrade() -> None:
    op.drop_index("ix_episode_output_variants_profile_code", table_name="episode_output_variants")
    op.drop_index("ix_episode_output_variants_project_id", table_name="episode_output_variants")
    op.drop_index("ix_episode_output_variants_output_id", table_name="episode_output_variants")
    op.drop_table("episode_output_variants")
