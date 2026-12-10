"""能力路由的降级链：主模型失败后换备选模型再试。

覆盖：降级链随任务快照冻结、切换按链序推进、链走完后的终态口径、
以及「策略说不切备选就不切」这条边界。
"""

import uuid

import pytest

from app.domains.generation import service as generation_service
from app.domains.models import service as models_service
from app.domains.models.constants import parse_fallback_strategy

BASE_URL = "https://gateway.example.com/v1"
API_KEY = "sk-live-abcdefgh1234"
PRIMARY_MODEL = "gateway-text-1"
BACKUP_MODEL = "gateway-text-2"


@pytest.fixture(autouse=True)
def remote_provider(monkeypatch: pytest.MonkeyPatch):
    """把上游网关指向桩：主模型报 503，备选模型正常返回。"""
    state = {"primary_status": 503}

    def handler(request):
        path = request.url.path
        if path.endswith("/models"):
            return _models_response()
        if path.endswith("/chat/completions"):
            model = _requested_model(request)
            if model == PRIMARY_MODEL and state["primary_status"] != 200:
                return _models_response(status=state["primary_status"])
            return _chat_response()
        return _models_response(status=404)

    import httpx

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(
        "app.infrastructure.providers.openai_compatible.get_http_client", lambda: client
    )
    return state


def _models_response(status: int = 200):
    import httpx

    if status != 200:
        return httpx.Response(status, json={"error": "upstream down"})
    return httpx.Response(
        200, json={"data": [{"id": PRIMARY_MODEL}, {"id": BACKUP_MODEL}]}
    )


def _chat_response():
    import httpx

    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-1",
            "choices": [{"message": {"content": "镜头一：雨夜街头，主角回身。"}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
        },
    )


def _requested_model(request) -> str:
    import json

    try:
        return str(json.loads(request.content).get("model") or "")
    except (ValueError, TypeError):
        return ""


def _create_provider(client, admin, *, name: str, model: str) -> dict:
    body = {
        "name": name,
        "base_url": BASE_URL,
        "api_key": API_KEY,
        "auth_type": "bearer",
        "capabilities": ["文本生成"],
        "region": "境内",
        "quota": "企业额度",
        "owner_mode": "企业托管",
    }
    response = client.post("/api/v1/providers", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    provider = response.json()["data"]
    tested = client.post(
        f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"], json={}
    )
    assert tested.status_code == 200, tested.text
    return tested.json()["data"]["provider"]


def _profile(client, admin, *, provider: str, model: str) -> dict:
    body = {"provider": provider, "model": model, "cap": "文本生成"}
    response = client.post("/api/v1/model-profiles", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _route(client, admin, primary_id: str, *, backup_id: str, fallback: str) -> dict:
    body = {
        "primary_id": primary_id,
        "backup_id": backup_id,
        "fallback": fallback,
        "reason": "主备分工",
    }
    response = client.post(
        "/api/v1/capabilities/文本生成/route", headers=admin["headers"], json=body
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"fb-{uuid.uuid4().hex[:6]}", "name": "降级验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_fallback_strategy_parsing_covers_every_option() -> None:
    """四种界面取值与历史取值都要落到明确口径上。"""
    auto = parse_fallback_strategy("自动降级 → 通知并保留任务")
    assert auto.use_backup is True
    assert auto.suspend_on_exhausted is False

    suspend = parse_fallback_strategy("自动降级 → 挂起并通知")
    assert suspend.use_backup is True
    assert suspend.suspend_on_exhausted is True

    single = parse_fallback_strategy("单模型 → 失败即挂起")
    assert single.use_backup is False
    assert single.suspend_on_exhausted is True

    none = parse_fallback_strategy("无")
    assert none.use_backup is False
    assert none.suspend_on_exhausted is False


def test_task_snapshot_freezes_the_fallback_chain(client, admin) -> None:
    """降级链在建任务时冻结进快照：路由之后改只影响新任务。"""
    primary = _create_provider(client, admin, name="主供应商", model=PRIMARY_MODEL)
    backup = _create_provider(client, admin, name="备供应商", model=BACKUP_MODEL)
    primary_profile = _profile(client, admin, provider=primary["code"], model=PRIMARY_MODEL)
    backup_profile = _profile(client, admin, provider=backup["code"], model=BACKUP_MODEL)
    _route(
        client,
        admin,
        primary_profile["id"],
        backup_id=backup_profile["id"],
        fallback="自动降级 → 通知并保留任务",
    )
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "text_generation", "prompt": "写一句冷开场"},
    )
    assert response.status_code == 201, response.text
    snapshot = response.json()["data"]["request_payload"]["model_snapshot"]
    assert snapshot["provider"] == primary["code"]
    assert [item["model"] for item in snapshot["fallbacks"]] == [BACKUP_MODEL]
    assert snapshot["degrade_policy"]["useBackup"] is True


def test_failed_primary_switches_to_the_backup_model(client, admin, db_session) -> None:
    """主模型返回 503 时换备选模型重试，任务最终成功并留下切换痕迹。"""
    primary = _create_provider(client, admin, name="主供应商", model=PRIMARY_MODEL)
    backup = _create_provider(client, admin, name="备供应商", model=BACKUP_MODEL)
    primary_profile = _profile(client, admin, provider=primary["code"], model=PRIMARY_MODEL)
    backup_profile = _profile(client, admin, provider=backup["code"], model=BACKUP_MODEL)
    _route(
        client,
        admin,
        primary_profile["id"],
        backup_id=backup_profile["id"],
        fallback="自动降级 → 通知并保留任务",
    )
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "text_generation", "prompt": "写一句冷开场"},
    )
    assert response.status_code == 201, response.text
    task_id = response.json()["data"]["id"]
    task = generation_service.execute_task_now(
        db_session,
        models_service.registry_for_project(db_session, project_id=project["record_id"]),
        generation_service.get_task_or_404(db_session, task_id),
    )
    # 主模型挂着、备选模型可用：第一次尝试失败后切备选重试，最终由备选模型出结果。
    assert task.status == "succeeded"
    assert task.provider_code == backup["code"]
    assert task.model_code == BACKUP_MODEL
    history = task.request_payload["fallback_history"]
    assert history[-1]["to"] == {"provider": backup["code"], "model": BACKUP_MODEL}


def test_degradation_leaves_audit_and_notification_traces(client, admin, db_session) -> None:
    """降级这件事既要进审计，也要通知项目负责人，不能只躺在请求体里。"""
    primary = _create_provider(client, admin, name="主供应商", model=PRIMARY_MODEL)
    backup = _create_provider(client, admin, name="备供应商", model=BACKUP_MODEL)
    primary_profile = _profile(client, admin, provider=primary["code"], model=PRIMARY_MODEL)
    backup_profile = _profile(client, admin, provider=backup["code"], model=BACKUP_MODEL)
    _route(
        client,
        admin,
        primary_profile["id"],
        backup_id=backup_profile["id"],
        fallback="自动降级 → 通知并保留任务",
    )
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "text_generation", "prompt": "写一句冷开场"},
    )
    assert response.status_code == 201, response.text
    task_id = response.json()["data"]["id"]
    generation_service.execute_task_now(
        db_session,
        models_service.registry_for_project(db_session, project_id=project["record_id"]),
        generation_service.get_task_or_404(db_session, task_id),
    )
    db_session.commit()

    audit = client.get(
        "/api/v1/audit-logs?action=generation.model_degraded", headers=admin["headers"]
    )
    assert audit.status_code == 200, audit.text
    rows = audit.json()["data"]
    assert len(rows) == 1
    assert rows[0]["resource_id"] == task_id
    assert rows[0]["details"]["to"]["model"] == BACKUP_MODEL
    assert rows[0]["details"]["from"]["model"] == PRIMARY_MODEL

    inbox = client.get(
        "/api/v1/notifications",
        headers=admin["headers"],
        params={"type": "模型降级", "project": project["id"]},
    )
    assert inbox.status_code == 200, inbox.text
    notifications = inbox.json()["data"]
    assert len(notifications) == 1
    assert BACKUP_MODEL in notifications[0]["reason"]


def test_single_model_strategy_never_switches_the_model(client, admin, db_session) -> None:
    """策略写明「单模型」时即便配了备选也不换模型。"""
    primary = _create_provider(client, admin, name="主供应商", model=PRIMARY_MODEL)
    backup = _create_provider(client, admin, name="备供应商", model=BACKUP_MODEL)
    primary_profile = _profile(client, admin, provider=primary["code"], model=PRIMARY_MODEL)
    backup_profile = _profile(client, admin, provider=backup["code"], model=BACKUP_MODEL)
    _route(
        client,
        admin,
        primary_profile["id"],
        backup_id=backup_profile["id"],
        fallback="单模型 → 失败即挂起",
    )
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "text_generation", "prompt": "写一句冷开场"},
    )
    assert response.status_code == 201, response.text
    task_id = response.json()["data"]["id"]
    task = generation_service.execute_task_now(
        db_session,
        models_service.registry_for_project(db_session, project_id=project["record_id"]),
        generation_service.get_task_or_404(db_session, task_id),
    )
    # 不切模型：仍用主模型，链走完后按策略挂起等人工。
    assert task.status == "paused"
    assert task.provider_code == primary["code"]
    assert "fallback_history" not in task.request_payload
