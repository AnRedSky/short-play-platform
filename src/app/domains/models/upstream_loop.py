"""进程内常驻巡检：没有 Celery Beat 的单机部署也能按间隔比对上游。

多个副本（以及 Beat）可能同时想巡检，因此每次巡检先抢一把 Redis 租约：
抢到才跑，抢不到说明别人正在跑，本轮直接跳过。Redis 不可用时只记一次告警，
绝不阻塞接口启动。
"""

import asyncio
import uuid
from contextlib import suppress

from app.config.logging import get_logger
from app.config.settings import get_settings
from app.domains.models import service as models_service
from app.domains.organizations import repository as organizations_repo
from app.infrastructure import redis as redis_infra
from app.infrastructure.db import SessionFactory

logger = get_logger(__name__)

LEASE_KEY = "models:upstream:check:lease"
LEASE_TTL_SECONDS = 600
TICK_SECONDS = 300

_lease_token: str | None = None


def acquire_lease(*, token: str | None = None) -> bool:
    """抢一次巡检租约：抢到返回真，已被别人持有返回假。"""
    global _lease_token
    value = token or uuid.uuid4().hex
    try:
        acquired = bool(
            redis_infra.get_redis_client().set(
                LEASE_KEY, value, nx=True, ex=LEASE_TTL_SECONDS
            )
        )
    except Exception as error:  # noqa: BLE001 - 租约不可用按「不跑」处理
        logger.warning("upstream check lease unavailable: %s", error)
        return False
    if acquired:
        _lease_token = value
    return acquired


def release_lease() -> None:
    """主动放掉自己持有的租约；不是自己持有的不动。"""
    global _lease_token
    if not _lease_token:
        return
    try:
        client = redis_infra.get_redis_client()
        if client.get(LEASE_KEY) == _lease_token:
            client.delete(LEASE_KEY)
    except Exception as error:  # noqa: BLE001 - 放不掉就等它自然过期
        logger.warning("upstream check lease release failed: %s", error)
    finally:
        _lease_token = None


def run_due_checks() -> dict:
    """跑一轮到期巡检：所有组织、只处理到期供应商。"""
    totals = {"organizations": 0, "checked": 0, "failed": 0}
    db = SessionFactory()
    try:
        organizations = organizations_repo.list_organizations(db)
        totals["organizations"] = len(organizations)
        for organization in organizations:
            result = models_service.upstream_check(
                db, organization_id=organization.id, only_due=True
            )
            totals["checked"] += len(result["checked"])
            totals["failed"] += len(result["failed"])
        db.commit()
    finally:
        db.close()
    return totals


def run_once() -> dict:
    """抢到租约才跑一轮；返回本轮实际做了什么，方便自检与日志。"""
    if models_service.upstream_check_interval_minutes() <= 0:
        return {"skipped": "disabled"}
    if not acquire_lease():
        return {"skipped": "lease"}
    try:
        return run_due_checks()
    finally:
        release_lease()


def enabled() -> bool:
    settings = get_settings()
    if not settings.model_upstream_inprocess_enabled:
        return False
    if models_service.upstream_check_interval_minutes() <= 0:
        return False
    # 测试环境不起后台协程：用例自己直接调 run_once 更可控。
    return not settings.app_env.is_test


async def run_forever() -> None:
    """接口进程内的巡检循环：每 TICK_SECONDS 试一次，抢不到租约就等下一轮。"""
    if not enabled():
        logger.info("in-process upstream check disabled")
        return
    logger.info("in-process upstream check started tick=%ss", TICK_SECONDS)
    while True:
        try:
            result = await asyncio.to_thread(run_once)
            if result.get("checked"):
                logger.info("in-process upstream check done: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - 单轮失败不能拖垮循环
            logger.warning("in-process upstream check failed: %s", error)
        await asyncio.sleep(TICK_SECONDS)


def start_background_task() -> asyncio.Task | None:
    if not enabled():
        return None
    return asyncio.create_task(run_forever())


async def stop_background_task(task: asyncio.Task | None) -> None:
    if task is None:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
