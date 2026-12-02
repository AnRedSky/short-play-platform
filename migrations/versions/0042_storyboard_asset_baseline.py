"""S5·AST-09：计划版本固化时记下资产基线。

Revision ID: 0042_storyboard_asset_baseline
Revises: 0041_generation_params
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0042_storyboard_asset_baseline"
down_revision: str | None = "0041_generation_params"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "storyboards",
        sa.Column(
            "asset_baseline",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("storyboards", "asset_baseline")
