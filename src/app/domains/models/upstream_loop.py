"""进程内常驻巡检：没有 Celery Beat 的单机部署也能按间隔比对上游。

多个副本（以及 Beat）可能同时想巡检，因此每次巡检先抢一把 Redis 租约：
抢到才跑，抢不到说明别人正在跑，本轮直接跳过。Redis 不可用时只记一次告警，
绝不阻塞接口启动。

连续失败（Redis 不可用、整轮抛错）会按指数退避拉长间隔，最多一小时一轮，
避免单机在依赖坏掉时每五分钟空转一次；供应商级失败另有冷却，不靠这里兜。
每轮结果记在模块状态里，健康检查据此判断巡检是否还在正常跑。
"""

import asyncio
import uuid
from contextlib import suppress
from datetime import datetime

from app.config.logging import get_logger
from app.config.settings import get_settings
from app.domains.models import service as models_service
from app.domains.organizations import repository as organizations_repo
from app.infrastructure import redis as redis_infra
from app.infrastructure.db import SessionFactory
from app.utils.datetime import format_display, utcnow

logger = get_logger(__name__)

LEASE_KEY = "models:upstream:check:lease"
LEASE_TTL_SECONDS = 600
TICK_SECONDS = 300
MAX_BACKOFF_SECONDS = 3600

_lease_token: str | None = None
_state: dict = {
    "lastRunAt": None,
    "lastResult": None,
    "consecutiveFailures": 0,
    "lastSkipped": None,
}


def _set_state(*, result: dict | None = None, failed: bool = False) -> None:
    if result is not None:
        _state["lastRunAt"] = utcnow()
        _state["lastResult"] = result
        _state["lastSkipped"] = result.get("skipped")
    _state["consecutiveFailures"] = (
        int(_state["consecutiveFailures"]) + 1 if failed else 0
    )


def reset_state() -> None:
    """清空运行状态：进程重启或自检时把「上次巡检」归零。"""
    _state.update(
        {
            "lastRunAt": None,
            "lastResult": None,
            "lastSkipped": None,
            "consecutiveFailures": 0,
        }
    )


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


def lease_state() -> str:
    """租约当前状态：``held`` 有人持有、``free`` 空闲、``unknown`` 读不到。"""
    try:
        return "held" if redis_infra.get_redis_client().get(LEASE_KEY) else "free"
    except Exception:  # noqa: BLE001 - 状态查询失败只报未知
        return "unknown"


def run_due_checks() -> dict:
    """跑一轮到期巡检：所有组织、只处理到期供应商。"""
    totals = {"organizations": 0, "checked": 0, "failed": 0, "registered": 0}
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
            totals["registered"] += sum(
                len(item["created"]) for item in result.get("registered", [])
            )
        db.commit()
    finally:
        db.close()
    return totals


def run_once() -> dict:
    """抢到租约才跑一轮；返回本轮实际做了什么，方便自检与日志。"""
    if models_service.upstream_check_interval_minutes() <= 0:
        _set_state(result={"skipped": "disabled"})
        return {"skipped": "disabled"}
    if not acquire_lease():
        lease_known = lease_state() != "unknown"
        result = {"skipped": "lease" if lease_known else "redis"}
        _set_state(result=result, failed=not lease_known)
        return result
    try:
        result = run_due_checks()
    except Exception:
        _set_state(failed=True)
        raise
    else:
        # 供应商级失败已有冷却兜底，不该拖慢整轮；只有整轮级故障才退避。
        _set_state(result=result)
        return result
    finally:
        release_lease()


def backoff_seconds(consecutive_failures: int) -> int:
    """连续失败时拉长间隔：300、600、1200 秒，最多一小时。"""
    if consecutive_failures <= 0:
        return TICK_SECONDS
    return min(TICK_SECONDS * (2 ** min(consecutive_failures, 3)), MAX_BACKOFF_SECONDS)


def next_delay_seconds() -> int:
    return backoff_seconds(int(_state["consecutiveFailures"]))


def enabled() -> bool:
    settings = get_settings()
    if not settings.model_upstream_inprocess_enabled:
        return False
    if models_service.upstream_check_interval_minutes() <= 0:
        return False
    # 测试环境不起后台协程：用例自己直接调 run_once 更可控。
    return not settings.app_env.is_test


def status() -> dict:
    """巡检状态：健康检查与运维排查共用，不暴露令牌。"""
    settings = get_settings()
    last_run = _state["lastRunAt"]
    return {
        "enabled": enabled(),
        "intervalMinutes": models_service.upstream_check_interval_minutes(),
        "tickSeconds": TICK_SECONDS,
        "nextDelaySeconds": next_delay_seconds(),
        "leaseState": lease_state(),
        "lastRunAt": _fmt(last_run),
        "lastResult": _state["lastResult"],
        "lastSkipped": _state["lastSkipped"],
        "consecutiveFailures": int(_state["consecutiveFailures"]),
        "autoRegister": bool(settings.model_upstream_auto_register_enabled),
    }


def _fmt(value: datetime | None) -> str:
    """巡检时间同样按展示时区给，空值保持空串（前端卡片自己决定占位）。"""
    if value is None:
        return ""
    return format_display(value)


async def run_forever() -> None:
    """接口进程内的巡检循环：跑一轮后按退避间隔等下一次。"""
    if not enabled():
        logger.info("in-process upstream check disabled")
        return
    logger.info("in-process upstream check started tick=%ss", TICK_SECONDS)
    while True:
        try:
            result = await asyncio.to_thread(run_once)
            if result.get("checked"):
                logger.info("in-process upstream check done: %s", result)
            elif result.get("skipped") == "redis":
                logger.warning("in-process upstream check skipped: redis unavailable")
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - 单轮失败不能拖垮循环
            logger.warning("in-process upstream check failed: %s", error)
        delay = next_delay_seconds()
        if delay != TICK_SECONDS:
            logger.info("in-process upstream check backs off %ss", delay)
        await asyncio.sleep(delay)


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
