"""Revision 0020: 素材按分集归属，成片输出可按集匹配渲染产物。"""

import sqlalchemy as sa
from alembic import op

revision = "0020_asset_episode"
down_revision = "0019_model_config"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("media_assets", sa.Column("episode_number", sa.Integer(), nullable=True))
    op.create_index(
        "ix_media_assets_episode_number", "media_assets", ["episode_number"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_media_assets_episode_number", table_name="media_assets")
    op.drop_column("media_assets", "episode_number")
