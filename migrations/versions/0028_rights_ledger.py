"""Revision 0028: 权利与授权台账表。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0028_rights_ledger"
down_revision = "0027_audio_closure"
branch_labels = None
depends_on = None


def _timestamps() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    op.execute("CREATE SEQUENCE IF NOT EXISTS right_record_code_seq START WITH 1")

    op.create_table(
        "rights_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False, server_default="生成内容"),
        sa.Column("owner", sa.String(length=160), nullable=False),
        sa.Column("proof", sa.Text(), nullable=False),
        sa.Column("scope_note", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("region", sa.String(length=80), nullable=False, server_default="中国大陆"),
        sa.Column("term", sa.String(length=40), nullable=False, server_default="随项目"),
        sa.Column("commercial", sa.String(length=40), nullable=False, server_default="可商用"),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="有效"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
        sa.UniqueConstraint("code", name="uq_rights_records_code"),
        sa.UniqueConstraint(
            "project_id", "subject", "kind", name="uq_rights_records_subject"
        ),
    )
    op.create_index("ix_rights_records_project_id", "rights_records", ["project_id"])
    op.create_index("ix_rights_records_status", "rights_records", ["status"])
    op.create_index("ix_rights_records_expires_on", "rights_records", ["expires_on"])


def downgrade() -> None:
    op.drop_index("ix_rights_records_expires_on", table_name="rights_records")
    op.drop_index("ix_rights_records_status", table_name="rights_records")
    op.drop_index("ix_rights_records_project_id", table_name="rights_records")
    op.drop_table("rights_records")
    op.execute("DROP SEQUENCE IF EXISTS right_record_code_seq")
