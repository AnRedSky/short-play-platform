"""S7·WSP-12 补强：清掉早期冒号式权限码，鉴权只留点分码。

B-01 之前的权限码写作 ``audit:read`` 这种冒号形式，后来统一成 ``audit.read``，
服务端 guard 只认点分码。库里却仍留着一批冒号码：平台管理员角色因此挂着 46 项授权，
其中 10 项永远不会被校验；角色详情、账号权限清单、前端映射三方对不上，
界面只能说「46 项里的 36 项生效」。

这次只删数据、不改结构：先从角色授权与直授记录里摘掉冒号码的关联，
再删掉权限字典里的冒号码行。点分码一条不动。

Revision ID: 0050_purge_legacy_perms
Revises: 0049_timeline_finecut_sync
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050_purge_legacy_perms"
down_revision: str | None = "0049_timeline_finecut_sync"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LEGACY = "permissions.code LIKE '%:%'"


def upgrade() -> None:
    op.execute(
        sa.text(
            f"DELETE FROM role_permissions WHERE permission_id IN (SELECT id FROM permissions WHERE {_LEGACY})"
        )
    )
    op.execute(
        sa.text(
            f"DELETE FROM permission_grants WHERE permission_id IN (SELECT id FROM permissions WHERE {_LEGACY})"
        )
    )
    op.execute(sa.text(f"DELETE FROM permissions WHERE {_LEGACY}"))


def downgrade() -> None:
    # 冒号码已不在鉴权链路上，恢复它们既无意义也会重新制造「挂而不生效」的授权，故不复原。
    pass
