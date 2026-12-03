"""S7·WSP-12 补强：把已有质检报告的最新结论回填到项目上。

项目实体上的质量字段此前没有被任何流程写入，跑过质检的项目在项目详情、审核页与项目列表里
仍显示空或「未开始」。写入侧已在生成报告时同步（见 quality_service.run_quality），
这里把历史报告的最新一条结论补到对应项目上，只填还没有值的项目，不覆盖人工填写的说明。

Revision ID: 0054_project_quality_backfill
Revises: 0053_episodes_from_timelines
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0054_project_quality_backfill"
down_revision: str | None = "0053_episodes_from_timelines"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LABELS = {"PASS": "通过", "REVIEW_REQUIRED": "待复核", "FAIL": "未通过"}


def upgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            """
            SELECT DISTINCT ON (project_id) project_id, result
            FROM quality_reports
            ORDER BY project_id, created_at DESC, code DESC
            """
        )
    ).all()
    for project_id, result in rows:
        connection.execute(
            sa.text(
                """
                UPDATE projects SET quality = :label
                WHERE id = :project_id
                  AND COALESCE(quality, '') = ''
                """
            ),
            {"label": LABELS.get(result, result), "project_id": project_id},
        )


def downgrade() -> None:
    # 回填值无法与人工填写的质量说明区分，故不回退。
    pass
