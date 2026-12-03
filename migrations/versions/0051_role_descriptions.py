"""S7·WSP-12 补强：给存量角色补上职责说明。

角色是产品定义的一部分，说明写进模板后，新建组织能直接拿到；
但存量角色只在开通时按当时的模板建过一次，不会自己补文案，
「角色与权限」页就会一直显示「未写职责说明」。这里按角色编码补空值，不覆盖组织自己写的说明。

Revision ID: 0051_role_descriptions
Revises: 0050_purge_legacy_perms
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051_role_descriptions"
down_revision: str | None = "0050_purge_legacy_perms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DESCRIPTIONS = {
    "administrator": "平台级管理员，覆盖全部权限码，负责组织、模型与平台配置",
    "admin": "企业管理员，管组织架构、成员授权、项目与成本，不含平台级配置与内容生产",
    "ops": "系统运维，只读平台状态并可改平台配置，不接触业务数据",
    "dept": "部门负责人，管本部门成员与项目授权，可设预算、看合规与经营数据",
    "owner": "项目负责人，对单部作品的创作、生产、质检、审核与交付全流程负责",
    "staff": "制作员工，执行创作与生产任务，可发起项目，不管组织与成本策略",
    "auditor": "审计经营，只读企业、项目、成本、合规与质量数据，可导出审计记录",
}


def upgrade() -> None:
    for code, description in _DESCRIPTIONS.items():
        op.execute(
            sa.text(
                "UPDATE roles SET description = :description "
                "WHERE code = :code AND (description IS NULL OR btrim(description) = '')"
            ).bindparams(description=description, code=code)
        )


def downgrade() -> None:
    # 补的是说明文案，回滚会把界面重新变成空白列，没有意义，故只保留升级。
    pass
