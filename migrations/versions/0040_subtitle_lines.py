"""字幕字条与台词同源：字幕逐句文本、时间轴与出处。

Revision ID: 0040_subtitle_lines
Revises: 0039_script_body_blocks

原字幕轨只有版本、行数与状态，没有逐条文本，字幕只能从时间线片段猜。本次补三件事：
字条表承载逐句文本与时间轴；每条字条记下所属剧本版本与段落号，校对改字也改不掉出处；
字幕轨记下生成时依据的剧本版本，台词再出版本时据此判定过期。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0040_subtitle_lines"
down_revision: str | None = "0039_script_body_blocks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "subtitle_tracks",
        sa.Column("source_script_version_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_subtitle_tracks_source_script_version_id",
        "subtitle_tracks",
        "script_versions",
        ["source_script_version_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "subtitle_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("track_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("end_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("text", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("speaker", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("source_script_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_block_number", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["subtitle_tracks.id"],
            name="fk_subtitle_lines_track_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_script_version_id"],
            ["script_versions.id"],
            name="fk_subtitle_lines_source_script_version_id",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("track_id", "line_number", name="uq_subtitle_lines_track_number"),
    )
    op.create_index("ix_subtitle_lines_track_id", "subtitle_lines", ["track_id"])
    op.create_index(
        "ix_subtitle_lines_source_script_version_id",
        "subtitle_lines",
        ["source_script_version_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_subtitle_lines_source_script_version_id", table_name="subtitle_lines"
    )
    op.drop_index("ix_subtitle_lines_track_id", table_name="subtitle_lines")
    op.drop_table("subtitle_lines")
    op.drop_constraint(
        "fk_subtitle_tracks_source_script_version_id", "subtitle_tracks", type_="foreignkey"
    )
    op.drop_column("subtitle_tracks", "source_script_version_id")
