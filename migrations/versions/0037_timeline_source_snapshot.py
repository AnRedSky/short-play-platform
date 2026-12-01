"""Revision 0037: 时间线记录建版时的上游指纹，剧本或分镜变更后草稿自动判为过期。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0037_timeline_source_snapshot"
down_revision = "0036_final_review_binding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "timeline_versions",
        sa.Column(
            "source_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "timeline_versions",
        sa.Column(
            "source_digest",
            sa.String(64),
            nullable=False,
            server_default="",
        ),
    )


def downgrade() -> None:
    op.drop_column("timeline_versions", "source_digest")
    op.drop_column("timeline_versions", "source_snapshot")
