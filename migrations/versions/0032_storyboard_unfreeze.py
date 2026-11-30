"""Revision 0032: 计划解冻申请，固化后改计划须留理由与审批人。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0032_storyboard_unfreeze"
down_revision = "0031_storyboard_lock"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "storyboard_unfreeze_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "storyboard_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("storyboards.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="待审批"),
        sa.Column(
            "requested_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "decided_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.String(length=200), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_storyboard_unfreeze_requests_storyboard_id",
        "storyboard_unfreeze_requests",
        ["storyboard_id"],
    )
    op.create_index(
        "ix_storyboard_unfreeze_requests_status",
        "storyboard_unfreeze_requests",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_storyboard_unfreeze_requests_status",
        table_name="storyboard_unfreeze_requests",
    )
    op.drop_index(
        "ix_storyboard_unfreeze_requests_storyboard_id",
        table_name="storyboard_unfreeze_requests",
    )
    op.drop_table("storyboard_unfreeze_requests")
