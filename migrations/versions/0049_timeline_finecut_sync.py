"""S7·CUT-11 补强：时间线记录最近一次精剪的音频与字幕对齐口径。

精剪保存时会把音频轨与字幕轨按新时间轴重排，卡片需要回显「对齐了几条、几条被截断」。
这份计数若只在保存回执里给一次，用户下次打开卡片就看不到了，因此单独落一列。

Revision ID: 0049_timeline_finecut_sync
Revises: 0048_character_baselines
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0049_timeline_finecut_sync"
down_revision: str | None = "0048_character_baselines"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "timeline_versions",
        sa.Column(
            "finecut_sync",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("timeline_versions", "finecut_sync")
