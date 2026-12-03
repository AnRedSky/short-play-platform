"""S7·WSP-12 补强：项目落库「归属部门」。

新建项目弹窗一直有「归属部门」这一项，但后端 Project 没有对应列，选完即丢：项目列表的
部门筛选、项目概览的「负责人 / 部门」都读不到值。这里补上可空外键，建项时按所选部门写入。

Revision ID: 0055_project_department
Revises: 0054_project_quality_backfill
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0055_project_department"
down_revision: str | None = "0054_project_quality_backfill"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("department_id", sa.Uuid(), nullable=True))
    op.create_index("ix_projects_department_id", "projects", ["department_id"])
    op.create_foreign_key(
        "fk_projects_department_id_departments",
        "projects",
        "departments",
        ["department_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_projects_department_id_departments", "projects", type_="foreignkey")
    op.drop_index("ix_projects_department_id", table_name="projects")
    op.drop_column("projects", "department_id")
