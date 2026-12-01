"""Revision 0035: 换主模型留痕，切换前后的模型与时间供首轮回执比对。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0035_route_switch_receipt"
down_revision = "0034_provider_upstream_models"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column(
        "model_providers",
        sa.Column("upstream_error_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "capability_route_switches",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "organization_id",
            UUID,
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("capability", sa.String(40), nullable=False),
        sa.Column(
            "from_profile_id",
            UUID,
            sa.ForeignKey("model_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "to_profile_id",
            UUID,
            sa.ForeignKey("model_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("from_model", sa.String(120), nullable=False, server_default=""),
        sa.Column("to_model", sa.String(120), nullable=False, server_default=""),
        sa.Column("from_provider", sa.String(60), nullable=False, server_default=""),
        sa.Column("to_provider", sa.String(60), nullable=False, server_default=""),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "changed_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("route_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("switched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_capability_route_switches_organization_id",
        "capability_route_switches",
        ["organization_id"],
    )
    op.create_index(
        "ix_capability_route_switches_capability",
        "capability_route_switches",
        ["capability"],
    )


def downgrade() -> None:
    op.drop_index("ix_capability_route_switches_capability", table_name="capability_route_switches")
    op.drop_index(
        "ix_capability_route_switches_organization_id", table_name="capability_route_switches"
    )
    op.drop_table("capability_route_switches")
    op.drop_column("model_providers", "upstream_error_at")
