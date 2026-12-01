"""Revision 0034: 供应商上游模型巡检，记录最近一次拉到的清单与检测时间。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0034_provider_upstream_models"
down_revision = "0033_shot_candidate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "model_providers",
        sa.Column(
            "upstream_models",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "model_providers",
        sa.Column("upstream_checked_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("model_providers", "upstream_checked_at")
    op.drop_column("model_providers", "upstream_models")
