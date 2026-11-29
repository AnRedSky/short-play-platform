"""Revision 0019: model provider configuration, model profiles and capability routes."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0019_model_config"
down_revision = "0018_ops_backups"
branch_labels = None
depends_on = None

JSON_EMPTY_LIST = sa.text("'[]'::jsonb")
JSON_EMPTY_OBJECT = sa.text("'{}'::jsonb")
NOW = sa.text("now()")


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    ]


def upgrade() -> None:
    op.create_table(
        "model_providers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("adapter", sa.String(length=40), nullable=False, server_default="openai_compatible"),
        sa.Column("base_url", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("auth_type", sa.String(length=20), nullable=False, server_default="bearer"),
        sa.Column("auth_header", sa.String(length=80), nullable=False, server_default="Authorization"),
        sa.Column("auth_scheme", sa.String(length=40), nullable=False, server_default="Bearer"),
        sa.Column("credential_ciphertext", sa.Text(), nullable=True),
        sa.Column("credential_hint", sa.String(length=40), nullable=False, server_default=""),
        sa.Column(
            "capabilities", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
            server_default=JSON_EMPTY_LIST,
        ),
        sa.Column("region", sa.String(length=40), nullable=False, server_default="境内"),
        sa.Column("quota_note", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("owner_mode", sa.String(length=20), nullable=False, server_default="企业托管"),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="启用"),
        sa.Column("verify_status", sa.String(length=20), nullable=False, server_default="未验证"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verify_error", sa.String(length=300), nullable=True),
        sa.Column(
            "default_for", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
            server_default=JSON_EMPTY_LIST,
        ),
        sa.Column("request_timeout_seconds", sa.Integer(), nullable=False, server_default="30"),
        sa.Column(
            "extra_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
            server_default=JSON_EMPTY_OBJECT,
        ),
        sa.Column("config_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "code", name="uq_model_providers_org_code"),
    )
    op.create_index("ix_model_providers_organization_id", "model_providers", ["organization_id"])
    op.create_index("ix_model_providers_status", "model_providers", ["status"])

    op.create_table(
        "model_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("provider_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("capability", sa.String(length=40), nullable=False),
        sa.Column("io_spec", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("limits", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("price_note", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="CNY"),
        sa.Column("license", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="待验证"),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="管理员登记"),
        sa.Column(
            "params", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
            server_default=JSON_EMPTY_OBJECT,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("config_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["provider_id"], ["model_providers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "provider_id", "model_id", "capability",
            name="uq_model_profiles_org_provider_model_cap",
        ),
        sa.UniqueConstraint("organization_id", "code", name="uq_model_profiles_org_code"),
    )
    op.create_index("ix_model_profiles_organization_id", "model_profiles", ["organization_id"])
    op.create_index("ix_model_profiles_provider_id", "model_profiles", ["provider_id"])
    op.create_index("ix_model_profiles_capability", "model_profiles", ["capability"])
    op.create_index("ix_model_profiles_status", "model_profiles", ["status"])

    op.create_table(
        "capability_routes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("capability", sa.String(length=40), nullable=False),
        sa.Column("primary_profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("backup_profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("fallback_strategy", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("changed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_timestamps(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["primary_profile_id"], ["model_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["backup_profile_id"], ["model_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "capability", name="uq_capability_routes_org_cap"),
    )
    op.create_index("ix_capability_routes_organization_id", "capability_routes", ["organization_id"])


def downgrade() -> None:
    op.drop_table("capability_routes")
    op.drop_table("model_profiles")
    op.drop_table("model_providers")
