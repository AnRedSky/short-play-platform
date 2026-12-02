"""S6·DLV-14：质检规则参数化、版本化与生效范围。

Revision ID: 0045_quality_rule_versions
Revises: 0044_lip_sync_checks
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0045_quality_rule_versions"
down_revision: str | None = "0044_lip_sync_checks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "quality_rules",
        sa.Column(
            "params",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "quality_rules",
        sa.Column(
            "scope",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "quality_reports",
        sa.Column(
            "rules_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.create_table(
        "quality_rule_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("rule_code", sa.String(length=60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default=""),
        sa.Column(
            "params",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "scope",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "changed_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "rule_code", "version", name="uq_quality_rule_versions_rule_version"
        ),
    )
    op.create_index("ix_quality_rule_versions_rule_code", "quality_rule_versions", ["rule_code"])


def downgrade() -> None:
    op.drop_index("ix_quality_rule_versions_rule_code", table_name="quality_rule_versions")
    op.drop_table("quality_rule_versions")
    op.drop_column("quality_reports", "rules_snapshot")
    op.drop_column("quality_rules", "scope")
    op.drop_column("quality_rules", "params")
