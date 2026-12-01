"""剧本正文段落表与存量搬迁：场次概述、对白整理成版本内连续编号的段落。

Revision ID: 0039_script_body_blocks
Revises: 0038_audio_file_fields

正文原先只有 ``script_versions.content`` 一段纯文本，加上场次与对白两张明细表；
段落表把「可编辑的最小单元」独立出来，供跨设备读写、段落级并发控制与字幕同源使用。
本次搬迁只做「能确定」的映射：场次概述成为该场第一条动作段落，对白按场内序号成为
对白段落；纯文本原文保留在版本行上作为历史快照，不做猜测性切分。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039_script_body_blocks"
down_revision: str | None = "0038_audio_file_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


LEGACY_ROWS_SQL = """
WITH legacy AS (
    SELECT sc.script_version_id,
           sc.id AS script_scene_id,
           sc.scene_number,
           0 AS kind_rank,
           0 AS order_number,
           '动作' AS block_type,
           '' AS speaker,
           btrim(sc.summary) AS content
    FROM script_scenes sc
    WHERE btrim(sc.summary) <> ''
    UNION ALL
    SELECT sc.script_version_id,
           sc.id,
           sc.scene_number,
           1,
           d.order_number,
           '对白',
           d.character_name,
           d.content
    FROM script_dialogues d
    JOIN script_scenes sc ON sc.id = d.script_scene_id
    WHERE btrim(d.content) <> ''
)
INSERT INTO script_blocks (
    id,
    script_version_id,
    script_scene_id,
    block_number,
    block_type,
    speaker,
    content,
    note,
    revision,
    created_at,
    updated_at
)
SELECT gen_random_uuid(),
       script_version_id,
       script_scene_id,
       row_number() OVER (
           PARTITION BY script_version_id
           ORDER BY scene_number, kind_rank, order_number
       ),
       block_type,
       speaker,
       content,
       '',
       1,
       now(),
       now()
FROM legacy
ORDER BY script_version_id, scene_number, kind_rank, order_number
"""


def upgrade() -> None:
    op.create_table(
        "script_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("script_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("script_scene_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("block_number", sa.Integer(), nullable=False),
        sa.Column("block_type", sa.String(length=20), nullable=False, server_default="动作"),
        sa.Column("speaker", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("note", sa.String(length=200), nullable=False, server_default=""),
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
            ["script_version_id"],
            ["script_versions.id"],
            name="fk_script_blocks_script_version_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["script_scene_id"],
            ["script_scenes.id"],
            name="fk_script_blocks_script_scene_id",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "script_version_id", "block_number", name="uq_script_blocks_version_number"
        ),
    )
    op.create_index(
        "ix_script_blocks_script_version_id", "script_blocks", ["script_version_id"]
    )
    op.create_index("ix_script_blocks_script_scene_id", "script_blocks", ["script_scene_id"])
    # 存量搬迁：只搬场次概述与对白，空内容不产生空段落；重复执行不会重复建段。
    op.execute(LEGACY_ROWS_SQL)


def downgrade() -> None:
    op.drop_index("ix_script_blocks_script_scene_id", table_name="script_blocks")
    op.drop_index("ix_script_blocks_script_version_id", table_name="script_blocks")
    op.drop_table("script_blocks")
