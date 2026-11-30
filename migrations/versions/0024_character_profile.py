"""Revision 0024: 角色档案字段，创建表单不再挤在素材描述里。"""

import sqlalchemy as sa
from alembic import op

revision = "0024_character_profile"
down_revision = "0023_asset_code"
branch_labels = None
depends_on = None

COLUMNS = (
    ("role", sa.Column("role", sa.String(60), nullable=False, server_default="")),
    ("age", sa.Column("age", sa.String(20), nullable=False, server_default="")),
    ("appearance", sa.Column("appearance", sa.Text(), nullable=False, server_default="")),
    ("costume", sa.Column("costume", sa.Text(), nullable=False, server_default="")),
    ("goal", sa.Column("goal", sa.Text(), nullable=False, server_default="")),
    ("status", sa.Column("status", sa.String(20), nullable=False, server_default="草稿")),
)


def upgrade() -> None:
    for _, column in COLUMNS:
        op.add_column("characters", column)
    op.create_index("ix_characters_status", "characters", ["status"])


def downgrade() -> None:
    op.drop_index("ix_characters_status", table_name="characters")
    for name, _ in reversed(COLUMNS):
        op.drop_column("characters", name)
