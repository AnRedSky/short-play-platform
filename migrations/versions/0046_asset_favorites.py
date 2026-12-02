"""S7·AST-11：素材收藏表，支撑跨项目检索后的「常用素材」。

Revision ID: 0046_asset_favorites
Revises: 0045_quality_rule_versions
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046_asset_favorites"
down_revision: str | None = "0045_quality_rule_versions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "asset_favorites",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("asset_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "asset_id", name="uq_asset_favorites_user_asset"),
    )
    op.create_index("ix_asset_favorites_user_id", "asset_favorites", ["user_id"])
    op.create_index("ix_asset_favorites_asset_id", "asset_favorites", ["asset_id"])


def downgrade() -> None:
    op.drop_index("ix_asset_favorites_asset_id", table_name="asset_favorites")
    op.drop_index("ix_asset_favorites_user_id", table_name="asset_favorites")
    op.drop_table("asset_favorites")
