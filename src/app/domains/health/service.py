"""Health business rules: liveness and dependency readiness probes."""

from app.config.logging import get_logger
from app.domains.models import upstream_loop
from app.infrastructure import db as db_infra
from app.infrastructure import redis as redis_infra

logger = get_logger(__name__)


def liveness() -> str:
    return "ok"


def probe_postgresql() -> str:
    status = db_infra.check_connection()
    if status != "ok":
        logger.warning("Readiness probe failed for PostgreSQL")
    return status


def probe_redis() -> str:
    status = redis_infra.check_connection()
    if status != "ok":
        logger.warning("Readiness probe failed for Redis")
    return status


def readiness() -> tuple[str, dict[str, str], bool]:
    """Returns ``(status, components, ready)``."""
    components = {"postgresql": probe_postgresql(), "redis": probe_redis()}
    ready = all(value == "ok" for value in components.values())
    return ("ok" if ready else "degraded"), components, ready


def inspection() -> dict:
    """上游巡检的常驻状态：上次巡检时间、本轮是否抢到租约、连续失败次数。

    不参与就绪判定：巡检停摆要能看见，但不该让接口整体不可用。
    """
    return upstream_loop.status()
