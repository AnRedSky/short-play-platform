"""Revision 0030: 镜头补时长、机位、运镜与提示词字段，供编排与预览页直接取数。"""

import sqlalchemy as sa
from alembic import op

revision = "0030_shot_grammar"
down_revision = "0029_scene_location"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "shots",
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "shots",
        sa.Column("camera_angle", sa.String(length=40), nullable=False, server_default=""),
    )
    op.add_column(
        "shots",
        sa.Column("camera_move", sa.String(length=40), nullable=False, server_default=""),
    )
    op.add_column(
        "shots",
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    for column in ("prompt", "camera_move", "camera_angle", "duration_seconds"):
        op.drop_column("shots", column)
