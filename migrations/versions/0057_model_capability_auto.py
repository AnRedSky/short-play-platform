"""模型分类：按模型名修正历史上误登记为文本生成的嵌入式档案。

Revision ID: 0057_model_capability_auto
Revises: 0056_user_nickname
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0057_model_capability_auto"
down_revision: str | None = "0056_user_nickname"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """只修正高置信度的嵌入式模型，不改动已被路由引用或已有同名嵌入式档案的记录。"""
    op.execute(
        """
        UPDATE model_profiles AS p
        SET capability = 'embedding',
            io_spec = CASE WHEN p.io_spec = '' THEN '文本 → 向量' ELSE p.io_spec END
        WHERE p.capability = 'text_generation'
          AND (
            lower(p.model_id) LIKE '%embed%'
            OR lower(p.model_id) LIKE '%rerank%'
            OR lower(p.model_id) LIKE 'bge-%'
            OR lower(p.model_id) LIKE 'gte-%'
            OR lower(p.model_id) LIKE 'e5-%'
            OR lower(p.model_id) LIKE 'm3e-%'
          )
          AND NOT EXISTS (
            SELECT 1 FROM capability_routes r
            WHERE r.primary_profile_id = p.id OR r.backup_profile_id = p.id
          )
          AND NOT EXISTS (
            SELECT 1 FROM model_profiles q
            WHERE q.organization_id = p.organization_id
              AND q.provider_id = p.provider_id
              AND q.model_id = p.model_id
              AND q.capability = 'embedding'
          )
        """
    )


def downgrade() -> None:
    """分类修正不可逆：无法区分修正前原本就是文本生成的同名模型。"""
