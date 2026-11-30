"""Revision 0025: 质检人工确认字段与返工台账。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0025_quality_closure"
down_revision = "0024_character_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "quality_reports",
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "quality_reports",
        sa.Column("accepted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "quality_reports",
        sa.Column("accept_note", sa.Text(), nullable=False, server_default=""),
    )
    op.create_foreign_key(
        "fk_quality_reports_accepted_by_user",
        "quality_reports",
        "users",
        ["accepted_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "quality_reworks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("target", sa.String(length=200), nullable=False),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column(
            "report_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("quality_reports.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("round", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("cost", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="进行中"),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        sa.UniqueConstraint("code", name="uq_quality_reworks_code"),
    )
    op.create_index("ix_quality_reworks_project_id", "quality_reworks", ["project_id"])
    op.create_index("ix_quality_reworks_report_id", "quality_reworks", ["report_id"])


def downgrade() -> None:
    op.drop_index("ix_quality_reworks_report_id", table_name="quality_reworks")
    op.drop_index("ix_quality_reworks_project_id", table_name="quality_reworks")
    op.drop_table("quality_reworks")
    op.drop_constraint(
        "fk_quality_reports_accepted_by_user", "quality_reports", type_="foreignkey"
    )
    op.drop_column("quality_reports", "accept_note")
    op.drop_column("quality_reports", "accepted_by_user_id")
    op.drop_column("quality_reports", "accepted_at")
