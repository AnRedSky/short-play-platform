"""项目软删除：进回收站、可恢复、可彻底删除。

项目原先只有「终止 / 归档」两个终态，误建或联调项目只能一直留在列表里。这里给项目加删除时间、
删除人与删除原因，列表与详情默认排除；编号唯一约束收窄为「未删除项目内唯一」，删除后的编号可以
重新立项。彻底删除仍由服务层显式执行，不在迁移里删任何业务数据。

Revision ID: 0062_project_soft_delete
Revises: 0061_prop_state
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0062_project_soft_delete"
down_revision: str | None = "0061_prop_state"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("projects", sa.Column("deleted_by", sa.Uuid(), nullable=True))
    op.add_column(
        "projects",
        sa.Column("delete_reason", sa.Text(), nullable=False, server_default=""),
    )
    op.create_foreign_key(
        "fk_projects_deleted_by_users",
        "projects",
        "users",
        ["deleted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_projects_deleted_at", "projects", ["deleted_at"])

    # 原唯一约束覆盖已删除项目，会让同编号无法重新立项；改成只约束未删除行。
    op.drop_constraint("uq_projects_org_code", "projects", type_="unique")
    op.create_index(
        "uq_projects_org_code_active",
        "projects",
        ["organization_id", "code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    # 降级会恢复全局唯一：执行前必须先清理与未删除项目撞号的回收站记录，否则约束建不起来。
    op.drop_index("uq_projects_org_code_active", table_name="projects")
    op.create_unique_constraint(
        "uq_projects_org_code", "projects", ["organization_id", "code"]
    )
    op.drop_index("ix_projects_deleted_at", table_name="projects")
    op.drop_constraint("fk_projects_deleted_by_users", "projects", type_="foreignkey")
    op.drop_column("projects", "delete_reason")
    op.drop_column("projects", "deleted_by")
    op.drop_column("projects", "deleted_at")
