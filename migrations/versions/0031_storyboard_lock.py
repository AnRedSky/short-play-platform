"""Revision 0031: 分镜计划固化事件，记录固化时间与操作人。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0031_storyboard_lock"
down_revision = "0030_shot_grammar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "storyboards", sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "storyboards",
        sa.Column(
            "locked_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("storyboards", "locked_by")
    op.drop_column("storyboards", "locked_at")
