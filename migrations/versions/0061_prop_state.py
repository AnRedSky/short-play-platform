"""道具档案补状态变化：与外观版本的审核状态分开记。

道具卡上的「状态」原先读的是外观版本状态（草稿 / 已定稿），定稿页的「状态变化」也读同一字段，
交接时会把审核状态当成剧情里的物件变化。这里给道具补一列独立的状态变化，历史道具留空，
需求页按空值显示待补，不再借版本状态充数。

Revision ID: 0061_prop_state
Revises: 0060_shot_vfx_ambience
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0061_prop_state"
down_revision: str | None = "0060_shot_vfx_ambience"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "props",
        sa.Column("state", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("props", "state")
