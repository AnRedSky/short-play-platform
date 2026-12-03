"""S7·WSP-12 补强：收紧角色职责说明，去掉与角色名重复的开头。

说明列紧挨着角色名，原先每条都以「平台级管理员」「企业管理员」开头，等于把名字读了两遍。
这里改成只写职责边界与不做什么；为免覆盖组织自己改过的文案，只更新仍是上一版模板原文的行。

Revision ID: 0052_tighten_role_desc
Revises: 0051_role_descriptions
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052_tighten_role_desc"
down_revision: str | None = "0051_role_descriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 上一版模板原文 → 收紧后的说明
_TIGHTENED = {
    "administrator": (
        "平台级管理员，覆盖全部权限码，负责组织、模型与平台配置",
        "覆盖全部权限码，管组织、模型与平台配置；可代表组织执行所有操作",
    ),
    "admin": (
        "企业管理员，管组织架构、成员授权、项目与成本，不含平台级配置与内容生产",
        "管组织架构、成员授权、项目与成本；不含平台级配置，也不直接做内容生产",
    ),
    "ops": (
        "系统运维，只读平台状态并可改平台配置，不接触业务数据",
        "只读平台状态、可改平台配置；不接触业务数据",
    ),
    "dept": (
        "部门负责人，管本部门成员与项目授权，可设预算、看合规与经营数据",
        "管本部门成员与项目授权，可设预算、看合规与经营数据；不含跨部门与平台配置",
    ),
    "owner": (
        "项目负责人，对单部作品的创作、生产、质检、审核与交付全流程负责",
        "对单部作品的创作、生产、质检、审核与交付全流程负责；不涉组织治理",
    ),
    "staff": (
        "制作员工，执行创作与生产任务，可发起项目，不管组织与成本策略",
        "执行创作与生产任务、可发起项目；不管组织、成本策略与平台配置",
    ),
    "auditor": (
        "审计经营，只读企业、项目、成本、合规与质量数据，可导出审计记录",
        "只读企业、项目、成本、合规与质量数据，可导出审计记录；不能改任何业务数据",
    ),
}


def upgrade() -> None:
    for code, (current, tightened) in _TIGHTENED.items():
        op.execute(
            sa.text(
                "UPDATE roles SET description = :tightened "
                "WHERE code = :code AND description = :current"
            ).bindparams(tightened=tightened, code=code, current=current)
        )


def downgrade() -> None:
    for code, (current, tightened) in _TIGHTENED.items():
        op.execute(
            sa.text(
                "UPDATE roles SET description = :current "
                "WHERE code = :code AND description = :tightened"
            ).bindparams(tightened=tightened, code=code, current=current)
        )
