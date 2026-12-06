"""镜头补视觉要求与环境声：交接需求不再借质检状态充数。

六类生产需求里的「视觉」原先取镜头的质检字段，语义对不上，环境声也只能从空字段里找。
这里给镜头补两列独立备注，历史镜头留空，视觉需求按空值跳过、不伪造条目。

Revision ID: 0060_shot_vfx_ambience
Revises: 0059_prop_kind_owner
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060_shot_vfx_ambience"
down_revision: str | None = "0059_prop_kind_owner"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "shots",
        sa.Column("vfx_note", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "shots",
        sa.Column("ambience_note", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("shots", "ambience_note")
    op.drop_column("shots", "vfx_note")
