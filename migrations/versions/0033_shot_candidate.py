"""Revision 0033: 镜头候选选中，记录每个镜头当前采用的生成产物。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0033_shot_candidate"
down_revision = "0032_storyboard_unfreeze"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "shots",
        sa.Column(
            "selected_task_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("generation_tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "shots",
        sa.Column("selected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "shots",
        sa.Column(
            "selected_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("shots", "selected_by")
    op.drop_column("shots", "selected_at")
    op.drop_column("shots", "selected_task_id")
