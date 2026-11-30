"""Revision 0023: 素材业务编号，供线下台账与页面编号对齐。"""

import sqlalchemy as sa
from alembic import op

revision = "0023_asset_code"
down_revision = "0022_asset_auth_expiry"
branch_labels = None
depends_on = None

CODE_EXPRESSION = "'素材-' || lpad(nextval('asset_code_seq')::text, 6, '0')"


def upgrade() -> None:
    op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS asset_code_seq"))
    op.add_column("media_assets", sa.Column("code", sa.String(32), nullable=True))
    # 历史素材按入库先后顺序补号，保证编号与台账一致且不重复
    op.execute(
        sa.text(
            "UPDATE media_assets SET code = '素材-' || lpad("
            "nextval('asset_code_seq')::text, 6, '0') "
            "WHERE code IS NULL"
        )
    )
    op.alter_column("media_assets", "code", nullable=False)
    op.alter_column(
        "media_assets",
        "code",
        server_default=sa.text(CODE_EXPRESSION),
    )
    op.create_unique_constraint("uq_media_assets_code", "media_assets", ["code"])


def downgrade() -> None:
    op.drop_constraint("uq_media_assets_code", "media_assets", type_="unique")
    op.alter_column("media_assets", "code", server_default=None)
    op.drop_column("media_assets", "code")
    op.execute(sa.text("DROP SEQUENCE IF EXISTS asset_code_seq"))
