"""Revision 0022: 素材授权到期日，过期素材在页面上阻断进入生产。"""

import sqlalchemy as sa
from alembic import op

revision = "0022_asset_auth_expiry"
down_revision = "0021_upload_episode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "media_assets",
        sa.Column("authorization_expires_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("media_assets", "authorization_expires_at")
