"""设置中心：用户昵称落库。

Revision ID: 0056_user_nickname
Revises: 0055_project_department
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0056_user_nickname"
down_revision: str | None = "0055_project_department"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("nickname", sa.String(length=60), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("users", "nickname")
