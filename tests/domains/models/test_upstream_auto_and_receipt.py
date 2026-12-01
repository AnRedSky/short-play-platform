"""常驻上游巡检与换主模型回执：把「检测所有上游更新」变成常态，并验证切换收益。

巡检：按供应商的上次检测时间判断是否到期，到期才比对，未到期不重复拉上游。
回执：切换后第一条跑完的任务对照切换前的成功样本，给出快于或被于的结论。
"""

import uuid
from contextlib import contextmanager
from datetime import timedelta

import httpx
import pytest

from app.domains.generation.models import GenerationTask, TaskAttempt
from app.utils.datetime import utcnow

BASE_URL = "https://gateway.example.com/v1"
API_KEY = "sk-live-abcdefgh1234"
UPSTREAM = ["gateway-text-1", "gateway-text-2"]


@contextmanager
def _scope(session):
    """让常驻任务复用用例事务，省掉另开连接看不到未提交数据的问题。"""
    yield session


class _SessionAdapter:
    """包一层会话：常驻任务会 close，不能把用例自己的事务关掉。"""

    def __init__(self, session) -> None:
        self._session = session

    def __getattr__(self, name):
        return getattr(self._session, name)

    def close(self) -> None:
        return None


@pytest.fixture(autouse=True)
def gateway(monkeypatch: pytest.MonkeyPatch):
    def handler(request: httpx.Request) -> httpx.Response:
        # 坏网关固定 500：用来验证巡检失败后的冷却。
        if request.url.host == "gateway.invalid":
            return httpx.Response(500, json={"error": "upstream down"})
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": model} for model in UPSTREAM]})
        return httpx.Response(404, json={"error": "unknown path"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(
        "app.infrastructure.providers.openai_compatible.get_http_client", lambda: client
    )
    return client


def _provider_with_models(client, admin, models: list[str]) -> dict:
    provider = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": f"常驻巡检网关-{uuid.uuid4().hex[:4]}",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "capabilities": ["文本生成"],
        },
    ).json()["data"]
    client.post(f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"])
    for model in models:
        client.post(
            "/api/v1/model-profiles",
            headers=admin["headers"],
            json={"provider": provider["code"], "model": model, "cap": "文本生成"},
        )
    return provider


def _project(client, admin) -> str:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"receipt-{uuid.uuid4().hex[:6]}", "title": "回执验收项目"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["record_id"]


def _finished_task(
    db_session,
    project_id: str,
    *,
    model: str,
    status: str,
    duration_ms: int,
    created_at,
    finished_at,
) -> GenerationTask:
    task = GenerationTask(
        project_id=uuid.UUID(project_id),
        capability="text_generation",
        provider_code="receipt-provider",
        model_code=model,
        status=status,
        idempotency_key=uuid.uuid4().hex,
        attempt_count=1,
        created_at=created_at,
        finished_at=finished_at,
    )
    db_session.add(task)
    db_session.flush()
    db_session.add(
        TaskAttempt(
            task_id=task.id,
            attempt_number=1,
            status=status,
            duration_ms=duration_ms,
            started_at=finished_at - timedelta(milliseconds=duration_ms),
            finished_at=finished_at,
        )
    )
    db_session.commit()
    return task


def test_upstream_plan_marks_a_provider_due_and_resets_after_a_check(client, admin) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    plan = client.get("/api/v1/providers/upstream-plan", headers=admin["headers"]).json()["data"]
    assert plan["autoCheckEnabled"] is True
    assert plan["intervalMinutes"] > 0
    row = next(item for item in plan["providers"] if item["provider"] == provider["code"])
    assert row["due"] is True
    assert row["nextCheckAt"] == "—"

    client.post("/api/v1/providers/upstream-check", headers=admin["headers"])
    plan = client.get("/api/v1/providers/upstream-plan", headers=admin["headers"]).json()["data"]
    row = next(item for item in plan["providers"] if item["provider"] == provider["code"])
    assert row["due"] is False
    assert row["nextCheckAt"] != "—"


def test_only_due_check_skips_providers_checked_recently(client, admin) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    client.post("/api/v1/providers/upstream-check", headers=admin["headers"])

    again = client.post(
        "/api/v1/providers/upstream-check",
        headers=admin["headers"],
        json={"only_due": True},
    ).json()["data"]
    assert again["checked"] == []
    assert again["skipped"] == [provider["code"]]
    assert again["onlyDue"] is True


def test_only_due_check_includes_a_provider_whose_window_expired(client, admin, db_session) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    client.post("/api/v1/providers/upstream-check", headers=admin["headers"])

    from app.domains.models import repository as models_repo

    row = models_repo.get_provider_by_code(
        db_session, organization_id=admin["organization_id"], code=provider["code"]
    )
    row.upstream_checked_at = utcnow() - timedelta(days=2)
    db_session.commit()

    result = client.post(
        "/api/v1/providers/upstream-check",
        headers=admin["headers"],
        json={"only_due": True},
    ).json()["data"]
    assert [item["provider"] for item in result["checked"]] == [provider["code"]]


def test_disabled_auto_check_leaves_manual_check_only(client, admin, monkeypatch) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    monkeypatch.setattr(
        "app.domains.models.service.upstream_check_interval_minutes", lambda: 0
    )
    plan = client.get("/api/v1/providers/upstream-plan", headers=admin["headers"]).json()["data"]
    assert plan["autoCheckEnabled"] is False
    assert plan["due"] == 0
    row = next(item for item in plan["providers"] if item["provider"] == provider["code"])
    assert row["due"] is False

    result = client.post(
        "/api/v1/providers/upstream-check",
        headers=admin["headers"],
        json={"only_due": True},
    ).json()["data"]
    assert result["checked"] == []
    assert result["skipped"] == [provider["code"]]

    # 手动全量巡检仍然可用。
    manual = client.post(
        "/api/v1/providers/upstream-check", headers=admin["headers"]
    ).json()["data"]
    assert [item["provider"] for item in manual["checked"]] == [provider["code"]]


def test_failed_probe_cools_down_before_the_next_automatic_check(client, admin) -> None:
    """上游连不上时先冷却：常驻任务不会每轮都去撞同一个坏地址。"""
    provider = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": f"坏网关-{uuid.uuid4().hex[:4]}",
            "base_url": "https://gateway.invalid/v1",
            "api_key": API_KEY,
            "capabilities": ["文本生成"],
        },
    ).json()["data"]

    first = client.post("/api/v1/providers/upstream-check", headers=admin["headers"]).json()["data"]
    assert [item["provider"] for item in first["failed"]] == [provider["code"]]

    plan = client.get("/api/v1/providers/upstream-plan", headers=admin["headers"]).json()["data"]
    row = next(item for item in plan["providers"] if item["provider"] == provider["code"])
    assert row["due"] is False

    second = client.post(
        "/api/v1/providers/upstream-check",
        headers=admin["headers"],
        json={"only_due": True},
    ).json()["data"]
    assert second["checked"] == []
    assert second["failed"] == []
    assert second["skipped"] == [provider["code"]]


def test_periodic_task_checks_every_due_provider(client, admin, db_session, monkeypatch) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    from app.domains.models import tasks as models_tasks

    # 常驻任务跑在自己的会话里，这里把会话换成用例事务，断言才看得到同一批数据。
    monkeypatch.setattr(models_tasks, "session_scope", lambda: _scope(db_session))
    # 任务与接口进程共用一把租约，用例里直接放行。
    monkeypatch.setattr(models_tasks.upstream_loop, "acquire_lease", lambda **_: True)
    monkeypatch.setattr(models_tasks.upstream_loop, "release_lease", lambda: None)
    result = models_tasks.check_upstream_models()
    assert result["enabled"] is True
    assert result["organizations"] >= 1
    assert result["checked"] >= 1
    assert result["failed"] == 0

    plan = client.get("/api/v1/providers/upstream-plan", headers=admin["headers"]).json()["data"]
    row = next(item for item in plan["providers"] if item["provider"] == provider["code"])
    assert row["due"] is False


def test_receipt_waits_for_the_first_run_and_records_each_switch(client, admin) -> None:
    _provider_with_models(client, admin, ["gateway-text-1", "gateway-text-2"])
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    first, second = profiles[0], profiles[1]

    empty = client.get(
        "/api/v1/capabilities/text_generation/route-receipt", headers=admin["headers"]
    ).json()["data"]
    assert empty["available"] is False

    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": first["id"], "fallback": "无", "reason": "初始主模型"},
    )
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": second["id"], "fallback": "无", "reason": "换更稳的模型"},
    )
    receipt = client.get(
        "/api/v1/capabilities/text_generation/route-receipt", headers=admin["headers"]
    ).json()["data"]
    assert receipt["available"] is True
    assert receipt["from"]["model"] == first["model"]
    assert receipt["to"]["model"] == second["model"]
    assert receipt["reason"] == "换更稳的模型"
    assert receipt["pending"] is True
    assert receipt["verdict"] == "等待首轮"
    assert receipt["firstRun"] is None
    assert len(receipt["history"]) == 2

    # 主模型没变时不再记一条切换：只有降级策略变了。
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={
            "primary_id": second["id"],
            "fallback": "自动降级 → 通知并保留任务",
            "reason": "只调降级",
        },
    )
    receipt = client.get(
        "/api/v1/capabilities/text_generation/route-receipt", headers=admin["headers"]
    ).json()["data"]
    assert len(receipt["history"]) == 2
    assert receipt["reason"] == "换更稳的模型"


def test_route_trend_puts_each_version_side_by_side(client, admin, db_session) -> None:
    """收益趋势：每版只算自己的任务，给首轮耗时、平均耗时与成功率。"""
    _provider_with_models(client, admin, ["gateway-text-1", "gateway-text-2"])
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    first, second = profiles[0], profiles[1]
    project_id = _project(client, admin)

    empty = client.get(
        "/api/v1/capabilities/text_generation/route-trend", headers=admin["headers"]
    ).json()["data"]
    assert empty["available"] is False

    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": first["id"], "fallback": "无", "reason": "第一版"},
    )
    _finished_task(
        db_session,
        project_id,
        model=first["model"],
        status="succeeded",
        duration_ms=1200,
        created_at=utcnow(),
        finished_at=utcnow(),
    )
    _finished_task(
        db_session,
        project_id,
        model=first["model"],
        status="succeeded",
        duration_ms=800,
        created_at=utcnow(),
        finished_at=utcnow(),
    )
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": second["id"], "fallback": "无", "reason": "第二版"},
    )
    _finished_task(
        db_session,
        project_id,
        model=second["model"],
        status="succeeded",
        duration_ms=400,
        created_at=utcnow(),
        finished_at=utcnow(),
    )
    _finished_task(
        db_session,
        project_id,
        model=second["model"],
        status="failed",
        duration_ms=200,
        created_at=utcnow(),
        finished_at=utcnow(),
    )

    trend = client.get(
        "/api/v1/capabilities/text_generation/route-trend", headers=admin["headers"]
    ).json()["data"]
    assert trend["available"] is True
    versions = trend["versions"]
    assert [item["model"] for item in versions] == [first["model"], second["model"]]
    assert versions[0]["samples"] == 2
    assert versions[0]["successRate"] == 100
    assert versions[0]["avgDurationMs"] == 1000
    assert versions[0]["until"] != "至今"
    assert versions[1]["samples"] == 2
    assert versions[1]["succeeded"] == 1
    assert versions[1]["failed"] == 1
    assert versions[1]["successRate"] == 50
    assert versions[1]["firstDurationMs"] == 400
    assert versions[1]["until"] == "至今"
    assert trend["trend"] == "整体变快"
    assert trend["deltaMs"] == -600


def test_inprocess_loop_skips_when_another_replica_holds_the_lease(
    client, admin, db_session, monkeypatch
) -> None:
    """租约：别人在跑时本轮直接跳过，不重复拉上游。"""
    _provider_with_models(client, admin, ["gateway-text-1"])
    from app.domains.models import upstream_loop

    monkeypatch.setattr(upstream_loop, "SessionFactory", lambda: _SessionAdapter(db_session))
    monkeypatch.setattr(upstream_loop, "acquire_lease", lambda **_: False)

    skipped = upstream_loop.run_once()
    assert skipped == {"skipped": "lease"}

    plan = client.get("/api/v1/providers/upstream-plan", headers=admin["headers"]).json()["data"]
    assert plan["due"] >= 1


def test_inprocess_loop_runs_due_checks_with_the_lease(
    client, admin, db_session, monkeypatch
) -> None:
    _provider_with_models(client, admin, ["gateway-text-1"])
    from app.domains.models import upstream_loop

    monkeypatch.setattr(upstream_loop, "SessionFactory", lambda: _SessionAdapter(db_session))
    monkeypatch.setattr(upstream_loop, "acquire_lease", lambda **_: True)
    monkeypatch.setattr(upstream_loop, "release_lease", lambda: None)

    result = upstream_loop.run_once()
    assert result["organizations"] >= 1
    assert result["checked"] >= 1

    plan = client.get("/api/v1/providers/upstream-plan", headers=admin["headers"]).json()["data"]
    row = next(item for item in plan["providers"] if item["provider"].startswith("PRV-"))
    assert row["due"] is False


def test_trend_counts_a_tail_task_under_the_version_that_finished_it(
    client, admin, db_session
) -> None:
    """完成口径：第一版创建、第二版才跑完的任务归到第二版，并标出跨版完成。"""
    from sqlalchemy import select, update

    from app.domains.models.models import CapabilityRouteSwitch

    _provider_with_models(client, admin, ["gateway-text-1", "gateway-text-2"])
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    first, second = profiles[0], profiles[1]
    project_id = _project(client, admin)
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": first["id"], "fallback": "无", "reason": "第一版"},
    )
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": second["id"], "fallback": "无", "reason": "第二版"},
    )
    # 两版都落在过去，才有稳定的「第一版窗口 / 第二版窗口」可断言。
    switches = list(
        db_session.scalars(
            select(CapabilityRouteSwitch).order_by(CapabilityRouteSwitch.route_version)
        )
    )
    base = utcnow() - timedelta(minutes=20)
    db_session.execute(
        update(CapabilityRouteSwitch)
        .where(CapabilityRouteSwitch.id == switches[0].id)
        .values(switched_at=base)
    )
    db_session.execute(
        update(CapabilityRouteSwitch)
        .where(CapabilityRouteSwitch.id == switches[1].id)
        .values(switched_at=base + timedelta(minutes=10))
    )
    # 第一版创建、第一版跑完的常规样本。
    _finished_task(
        db_session,
        project_id,
        model=first["model"],
        status="succeeded",
        duration_ms=1000,
        created_at=base + timedelta(minutes=2),
        finished_at=base + timedelta(minutes=3),
    )
    # 第一版创建、第二版上线后才跑完的长尾任务。
    tail = _finished_task(
        db_session,
        project_id,
        model=first["model"],
        status="succeeded",
        duration_ms=3000,
        created_at=base + timedelta(minutes=5),
        finished_at=base + timedelta(minutes=15),
    )
    db_session.flush()
    trend = client.get(
        "/api/v1/capabilities/text_generation/route-trend", headers=admin["headers"]
    ).json()["data"]
    first_version, second_version = trend["versions"][0], trend["versions"][1]
    # 创建口径：第一版 2 条，第二版 0 条。
    assert first_version["samples"] == 2
    assert second_version["samples"] == 0
    # 完成口径：长尾任务落在第二版窗口，并标为跨版完成。
    assert first_version["completed"]["samples"] == 1
    assert second_version["completed"]["samples"] == 1
    assert second_version["completed"]["carriedOver"] == 1
    assert second_version["completed"]["avgDurationMs"] == 3000
    assert trend["carriedOver"] == 1
    assert tail.status == "succeeded"


def test_auto_register_turns_new_upstream_models_into_pending_profiles(
    client, admin, monkeypatch
) -> None:
    """开关开启时，上游新增模型登记为「待验证」档案；关闭时只记差集。"""
    from app.config.settings import get_settings

    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    settings = get_settings()
    monkeypatch.setattr(settings, "model_upstream_auto_register_enabled", True, raising=False)

    result = client.post(
        "/api/v1/providers/upstream-check", headers=admin["headers"]
    ).json()["data"]
    checked = next(item for item in result["checked"] if item["provider"] == provider["code"])
    assert checked["pendingAdd"] == ["gateway-text-2"]
    assert checked["registered"], checked

    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    added = [item for item in profiles if item["model"] == "gateway-text-2"]
    assert len(added) == 1
    assert added[0]["status"] == "待验证"
    assert "自动登记" in added[0]["note"]

    # 再巡检一次不会重复建档。
    again = client.post(
        "/api/v1/providers/upstream-check", headers=admin["headers"]
    ).json()["data"]
    row = next(item for item in again["checked"] if item["provider"] == provider["code"])
    assert row["pendingAdd"] == []
    assert row["registered"] == []
    listed = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    assert len([item for item in listed if item["model"] == "gateway-text-2"]) == 1


def test_inprocess_loop_backs_off_after_redis_failures(client, admin, monkeypatch) -> None:
    """Redis 不可用时不空转：记失败、返回 redis，并让下一轮间隔翻倍。"""
    _provider_with_models(client, admin, ["gateway-text-1"])
    from app.domains.models import upstream_loop

    upstream_loop.reset_state()
    monkeypatch.setattr(upstream_loop, "acquire_lease", lambda **_: False)
    monkeypatch.setattr(upstream_loop, "lease_state", lambda: "unknown")

    first = upstream_loop.run_once()
    assert first == {"skipped": "redis"}
    assert upstream_loop.status()["consecutiveFailures"] == 1
    assert upstream_loop.next_delay_seconds() == 600

    upstream_loop.run_once()
    assert upstream_loop.next_delay_seconds() == 1200

    body = client.get("/api/v1/health/inspection").json()
    assert body["inspection"]["leaseState"] == "unknown"
    assert body["inspection"]["lastSkipped"] == "redis"
    assert body["inspection"]["consecutiveFailures"] == 2
    upstream_loop.reset_state()


def test_inspection_status_reports_a_finished_round(client, admin, db_session, monkeypatch) -> None:
    """健康检查能看到上一轮结果：跑完一轮后时间、结果与租约状态都有值。"""
    _provider_with_models(client, admin, ["gateway-text-1"])
    from app.domains.models import upstream_loop

    upstream_loop.reset_state()
    monkeypatch.setattr(upstream_loop, "SessionFactory", lambda: _SessionAdapter(db_session))
    monkeypatch.setattr(upstream_loop, "acquire_lease", lambda **_: True)
    monkeypatch.setattr(upstream_loop, "release_lease", lambda: None)
    monkeypatch.setattr(upstream_loop, "lease_state", lambda: "free")

    result = upstream_loop.run_once()
    assert result["checked"] >= 1

    body = client.get("/api/v1/health/inspection").json()
    inspection = body["inspection"]
    assert inspection["lastRunAt"]
    assert inspection["lastResult"]["checked"] == result["checked"]
    assert inspection["leaseState"] == "free"
    assert inspection["consecutiveFailures"] == 0
    upstream_loop.reset_state()


def test_receipt_compares_the_first_run_against_the_previous_baseline(
    client, admin, db_session
) -> None:
    _provider_with_models(client, admin, ["gateway-text-1", "gateway-text-2"])
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    first, second = profiles[0], profiles[1]
    project_id = _project(client, admin)

    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": first["id"], "fallback": "无", "reason": "初始主模型"},
    )
    # 切换前的成功样本：1 秒跑完。
    _finished_task(
        db_session,
        project_id,
        model=first["model"],
        status="succeeded",
        duration_ms=1000,
        created_at=utcnow() - timedelta(hours=2),
        finished_at=utcnow() - timedelta(hours=2),
    )
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": second["id"], "fallback": "无", "reason": "换更快的模型"},
    )
    # 切换后的首轮：0.4 秒跑完。
    _finished_task(
        db_session,
        project_id,
        model=second["model"],
        status="succeeded",
        duration_ms=400,
        created_at=utcnow() + timedelta(seconds=1),
        finished_at=utcnow() + timedelta(seconds=1),
    )

    receipt = client.get(
        "/api/v1/capabilities/text_generation/route-receipt", headers=admin["headers"]
    ).json()["data"]
    assert receipt["pending"] is False
    assert receipt["baseline"]["samples"] == 1
    assert receipt["baseline"]["avgDurationMs"] == 1000
    assert receipt["firstRun"]["status"] == "succeeded"
    assert receipt["firstRun"]["durationMs"] == 400
    assert receipt["firstRun"]["model"] == second["model"]
    assert receipt["deltaMs"] == -600
    assert receipt["verdict"] == "快于切换前"
