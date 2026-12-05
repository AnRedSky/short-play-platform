"""工作区内容上云：故事、集纲与正文不再只存在浏览器里。

工作在本地内容仓里写完就只留在那一台机器上：换设备、清缓存或换浏览器，故事方案、分集大纲
和正文一起消失，后端只剩项目骨架。这里给每个项目一张内容快照表，存前端那份
「入口 + 方式 + 结构化内容」的原始载荷，带自增版本号，方便判断云端是否比本地旧。

Revision ID: 0058_workspace_content
Revises: 0057_model_capability_auto
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0058_workspace_content"
down_revision: str | None = "0057_model_capability_auto"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_contents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("entry", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("choice", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("project_id", name="uq_workspace_contents_project"),
    )
    op.create_index("ix_workspace_contents_updated_at", "workspace_contents", ["updated_at"])


def downgrade() -> None:
    op.drop_index("ix_workspace_contents_updated_at", table_name="workspace_contents")
    op.drop_table("workspace_contents")
