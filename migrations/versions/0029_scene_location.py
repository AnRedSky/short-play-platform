"""Revision 0029: 场景补场地档案字段与业务编号，供场地页直接取数。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0029_scene_location"
down_revision = "0028_rights_ledger"
branch_labels = None
depends_on = None

CODE_EXPRESSION = "'SC-' || lpad(nextval('scene_code_seq')::text, 4, '0')"


def upgrade() -> None:
    op.execute("CREATE SEQUENCE IF NOT EXISTS scene_code_seq START WITH 1")

    op.add_column("scenes", sa.Column("code", sa.String(length=40), nullable=True))
    op.add_column(
        "scenes",
        sa.Column("scene_type", sa.String(length=20), nullable=False, server_default="内景"),
    )
    op.add_column(
        "scenes",
        sa.Column("layout", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "scenes",
        sa.Column("lighting", sa.String(length=80), nullable=False, server_default=""),
    )
    op.add_column(
        "scenes",
        sa.Column("color_tone", sa.String(length=40), nullable=False, server_default=""),
    )
    op.add_column(
        "scenes",
        sa.Column("props_note", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "scenes",
        sa.Column(
            "rights_note", sa.String(length=160), nullable=False, server_default="AI 生成 · 无需授权"
        ),
    )
    op.add_column(
        "scenes",
        sa.Column(
            "reference_urls",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "scenes",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="待抽检"),
    )

    # 历史场景按入库顺序补号，保证编号稳定且唯一
    op.execute(
        sa.text(
            "UPDATE scenes SET code = 'SC-' || lpad(nextval('scene_code_seq')::text, 4, '0') "
            "WHERE code IS NULL"
        )
    )
    op.alter_column("scenes", "code", nullable=False)
    op.alter_column("scenes", "code", server_default=sa.text(CODE_EXPRESSION))
    op.create_unique_constraint("uq_scenes_code", "scenes", ["code"])


def downgrade() -> None:
    op.drop_constraint("uq_scenes_code", "scenes", type_="unique")
    op.alter_column("scenes", "code", server_default=None)
    for column in (
        "reference_urls",
        "status",
        "rights_note",
        "props_note",
        "color_tone",
        "lighting",
        "layout",
        "scene_type",
        "code",
    ):
        op.drop_column("scenes", column)
    op.execute(sa.text("DROP SEQUENCE IF EXISTS scene_code_seq"))
