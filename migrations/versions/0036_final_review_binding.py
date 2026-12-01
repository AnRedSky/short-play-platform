"""Revision 0036: 终审绑定成片版本，换版后旧终审不再对交付生效。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0036_final_review_binding"
down_revision = "0035_route_switch_receipt"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "final_reviews",
        sa.Column(
            "reviewed_outputs",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "final_reviews",
        sa.Column(
            "outputs_digest",
            sa.String(64),
            nullable=False,
            server_default="",
        ),
    )


def downgrade() -> None:
    op.drop_column("final_reviews", "outputs_digest")
    op.drop_column("final_reviews", "reviewed_outputs")
