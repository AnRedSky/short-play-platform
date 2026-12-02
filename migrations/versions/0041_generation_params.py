"""生成参数继承：项目级默认值 + 镜级覆盖，提交时合并生效。

Revision ID: 0041_generation_params
Revises: 0040_subtitle_lines

参数此前只存在于每次提交的请求体里：同一项目每镜都要重复填一遍，漏填就退回供应商默认，
谁也说不清某条任务到底用了哪组参数。本次补两处存放：项目上放默认值，镜头上放覆盖值；
提交任务时按「镜级覆盖 > 项目默认 > 请求显式传入」的优先级合并，并把这组参数的来源一并
记进任务请求体，回看任务即可解释每个值从哪来。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0041_generation_params"
down_revision: str | None = "0040_subtitle_lines"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column(
            "generation_defaults",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "shots",
        sa.Column(
            "generation_overrides",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("shots", "generation_overrides")
    op.drop_column("projects", "generation_defaults")
