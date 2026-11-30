"""Revision 0021: 直传会话记录归属分集，完成登记后与同步上传口径一致。"""

import sqlalchemy as sa
from alembic import op

revision = "0021_upload_episode"
down_revision = "0020_asset_episode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "asset_upload_sessions", sa.Column("episode_number", sa.Integer(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("asset_upload_sessions", "episode_number")
