"""道具台账补分类与归属：同表区分道具与服装。

道具表原来只有名称与描述，前端六类生产需求里的「道具」「服装」只能靠一个不存在的字段判断，
两类需求因此永远是空的。这里补两列：分类（道具/服装）与归属人物，历史行按「道具」回填。

Revision ID: 0059_prop_kind_owner
Revises: 0058_workspace_content
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0059_prop_kind_owner"
down_revision: str | None = "0058_workspace_content"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "props",
        sa.Column("kind", sa.String(length=20), nullable=False, server_default="道具"),
    )
    op.add_column(
        "props",
        sa.Column("owner", sa.String(length=120), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("props", "owner")
    op.drop_column("props", "kind")
