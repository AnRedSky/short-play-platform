"""S5·DLV-09：人工成片的来源标记与独立质检绑定。

Revision ID: 0043_output_source_quality
Revises: 0042_storyboard_asset_baseline
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043_output_source_quality"
down_revision: str | None = "0042_storyboard_asset_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "episode_outputs",
        sa.Column("source", sa.String(length=20), nullable=False, server_default="系统渲染"),
    )
    op.add_column(
        "episode_outputs",
        sa.Column("qc_result", sa.String(length=20), nullable=False, server_default=""),
    )
    op.add_column(
        "episode_outputs",
        sa.Column("quality_report_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_episode_outputs_quality_report_id",
        "episode_outputs",
        "quality_reports",
        ["quality_report_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_episode_outputs_quality_report_id", "episode_outputs", type_="foreignkey"
    )
    op.drop_column("episode_outputs", "quality_report_id")
    op.drop_column("episode_outputs", "qc_result")
    op.drop_column("episode_outputs", "source")
