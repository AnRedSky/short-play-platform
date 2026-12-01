"""Model domain background tasks: 上游模型清单的常驻巡检。

成熟网关（LiteLLM、New API）把「检测所有上游更新」做成常态：后台按间隔比对，
页面只显示待新增与待移除，写回仍由管理员确认。这里沿用同一分工，只比对留痕。
"""

from app.config.logging import get_logger
from app.domains.models import service as models_service
from app.domains.models import upstream_loop
from app.domains.models.constants import UPSTREAM_CHECK_TASK_NAME
from app.domains.organizations import repository as organizations_repo
from app.infrastructure.db import session_scope
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(name=UPSTREAM_CHECK_TASK_NAME)
def check_upstream_models() -> dict:
    """按间隔巡检所有组织的到期供应商，只记录差集，不改档案。

    与接口进程内的巡检共用一把 Redis 租约：谁抢到谁跑，避免 Beat 与副本重复拉上游。
    """
    if models_service.upstream_check_interval_minutes() <= 0:
        return {"enabled": False, "organizations": 0, "checked": 0, "failed": 0}
    if not upstream_loop.acquire_lease():
        return {"enabled": True, "skipped": "lease", "organizations": 0, "checked": 0, "failed": 0}
    try:
        totals = {"enabled": True, "organizations": 0, "checked": 0, "failed": 0}
        with session_scope() as db:
            organizations = organizations_repo.list_organizations(db)
            totals["organizations"] = len(organizations)
            for organization in organizations:
                result = models_service.upstream_check(
                    db, organization_id=organization.id, only_due=True
                )
                totals["checked"] += len(result["checked"])
                totals["failed"] += len(result["failed"])
                if result["failed"]:
                    logger.warning(
                        "upstream check failed for organization %s: %s",
                        organization.id,
                        ", ".join(item["provider"] for item in result["failed"]),
                    )
            db.commit()
        return totals
    finally:
        upstream_loop.release_lease()
