"""Revision 0026: 创意简报与创意方案表。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0026_creative_closure"
down_revision = "0025_quality_closure"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "creative_briefs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("genre", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("audience", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("style", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("constraints", sa.Text(), nullable=False, server_default=""),
        sa.Column("duration", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("ratio", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("language", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("mode", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="已确认"),
        sa.Column(
            "created_by",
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
        sa.UniqueConstraint("code", name="uq_creative_briefs_code"),
    )
    op.create_index("ix_creative_briefs_project_id", "creative_briefs", ["project_id"])

    op.create_table(
        "creative_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "brief_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("creative_briefs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("selling", sa.Text(), nullable=False, server_default=""),
        sa.Column("theme", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("hook", sa.Text(), nullable=False, server_default=""),
        sa.Column("risk", sa.Text(), nullable=False, server_default=""),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("engine", sa.String(length=40), nullable=False, server_default="规则拼装"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="候选"),
        sa.Column(
            "created_by",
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
        sa.UniqueConstraint("code", name="uq_creative_plans_code"),
    )
    op.create_index("ix_creative_plans_project_id", "creative_plans", ["project_id"])
    op.create_index("ix_creative_plans_brief_id", "creative_plans", ["brief_id"])


def downgrade() -> None:
    op.drop_index("ix_creative_plans_brief_id", table_name="creative_plans")
    op.drop_index("ix_creative_plans_project_id", table_name="creative_plans")
    op.drop_table("creative_plans")
    op.drop_index("ix_creative_briefs_project_id", table_name="creative_briefs")
    op.drop_table("creative_briefs")
