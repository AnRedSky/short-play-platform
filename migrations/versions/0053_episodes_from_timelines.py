"""S7·WSP-12 补强：为已有时间线补建分集行。

新建时间线时已经会补建对应的分集（见 delivery_service.create_timeline），
但此前建的线没有分集行，会出现「交付包说分集视频已就绪、分集页说这个项目还没有分集」。
这里按时间线把缺的分集补齐，只补缺失的集号，不动已有的片名、简介与状态。

Revision ID: 0053_episodes_from_timelines
Revises: 0052_tighten_role_desc
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0053_episodes_from_timelines"
down_revision: str | None = "0052_tighten_role_desc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO episodes (id, project_id, episode_number, title, synopsis, status)
            SELECT gen_random_uuid(), missing.project_id, missing.episode_number,
                   '第 ' || missing.episode_number || ' 集', '', 'draft'
            FROM (
                SELECT DISTINCT project_id, episode_number FROM timeline_versions
            ) AS missing
            WHERE NOT EXISTS (
                SELECT 1 FROM episodes
                WHERE episodes.project_id = missing.project_id
                  AND episodes.episode_number = missing.episode_number
            )
            """
        )
    )


def downgrade() -> None:
    # 补建的分集无法与人工新建的区分，且删掉会让时间线失去对应的集，故不回退。
    pass
