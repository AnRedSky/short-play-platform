"""音频条目文件字段：存储键、时长、采样率、来源与素材关联；存量打标待补。

Revision ID: 0038_audio_file_fields
Revises: 0037_timeline_source_snapshot
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038_audio_file_fields"
down_revision: str | None = "0037_timeline_source_snapshot"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "audio_assets",
        sa.Column("storage_key", sa.String(length=300), nullable=False, server_default=""),
    )
    op.add_column(
        "audio_assets",
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "audio_assets",
        sa.Column("sample_rate", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "audio_assets",
        sa.Column("origin", sa.String(length=20), nullable=False, server_default="存量待补"),
    )
    op.add_column(
        "audio_assets",
        sa.Column("media_asset_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_audio_assets_media_asset_id",
        "audio_assets",
        "media_assets",
        ["media_asset_id"],
        ["id"],
        ondelete="SET NULL",
    )
    # 存量为空的音频条目统一打标，进入待补清单。
    op.execute("UPDATE audio_assets SET origin = '存量待补' WHERE storage_key = ''")


def downgrade() -> None:
    op.drop_constraint("fk_audio_assets_media_asset_id", "audio_assets", type_="foreignkey")
    op.drop_column("audio_assets", "media_asset_id")
    op.drop_column("audio_assets", "origin")
    op.drop_column("audio_assets", "sample_rate")
    op.drop_column("audio_assets", "duration_ms")
    op.drop_column("audio_assets", "storage_key")
