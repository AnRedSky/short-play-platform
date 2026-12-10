"""LiteLLM 供应商在平台业务链路上的接入测试。

覆盖：供应商登记（含厂商参数）、模型档案登记、能力路由、生成任务派发。
"""

import uuid

import pytest

from app.domains.generation import service as generation_service
from app.domains.models import service as models_service
from app.infrastructure.providers.base import Capability

LITELLM_BASE_URL = "https://api.anthropic.com"
LITELLM_API_KEY = "sk-ant-live-abcdefgh1234"
MODEL_ID = "claude-3-5-sonnet-latest"


@pytest.fixture(autouse=True)
def stub_upstream(monkeypatch: pytest.MonkeyPatch):
    """把 LiteLLM 的清单读取与模型调用指向本地桩。"""

    def fake_completion(**kwargs):
        class _Message:
            content = "第一镜：雨夜。"

        class _Choice:
            message = _Message()
            finish_reason = "stop"

        class _Usage:
            prompt_tokens = 20
            completion_tokens = 8
            total_tokens = 28

        class _Raw:
            choices = [_Choice()]
            usage = _Usage()
            model = MODEL_ID

        return _Raw()

    def fake_discovery(config, **kwargs):
        from app.infrastructure.llm.discovery import DiscoveryResult

        return DiscoveryResult(models=(MODEL_ID,), detail="共 1 个可用模型")

    monkeypatch.setattr("litellm.completion", fake_completion)
    monkeypatch.setattr(
        "app.infrastructure.providers.litellm_provider.discover_models", fake_discovery
    )


def _create_provider(client, admin, *, verify: bool = False, **overrides) -> dict:
    body = {
        "name": "Anthropic 直连",
        "adapter": "litellm",
        "base_url": LITELLM_BASE_URL,
        "api_key": LITELLM_API_KEY,
        "auth_type": "bearer",
        "capabilities": ["文本生成"],
        "extra_config": {"vendor": "anthropic"},
        **overrides,
    }
    response = client.post("/api/v1/providers", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    provider = response.json()["data"]
    if verify:
        tested = client.post(
            f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"], json={}
        )
        assert tested.status_code == 200, tested.text
        provider = tested.json()["data"]["provider"]
    return provider


def _profile(
    client,
    admin,
    *,
    provider: str,
    model: str = MODEL_ID,
    params: dict | None = None,
) -> dict:
    body = {
        "provider": provider,
        "model": model,
        "cap": "文本生成",
        "note": "文本主生产模型",
    }
    if params is not None:
        body["params"] = params
    response = client.post("/api/v1/model-profiles", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_litellm_provider_can_be_registered_and_verified(client, admin) -> None:
    provider = _create_provider(client, admin)
    assert provider["adapter"] == "litellm"
    # 新建供应商与既有约定一致：先「未验证」，显式测试通过后才「已验证」。
    assert provider["verifyStatus"] == "未验证"
    verified = _create_provider(client, admin, verify=True, name="Anthropic 已验证")
    assert verified["verifyStatus"] == "已验证"


def test_litellm_provider_without_vendor_is_rejected(client, admin) -> None:
    body = {
        "name": "缺厂商的接入",
        "adapter": "litellm",
        "base_url": LITELLM_BASE_URL,
        "api_key": LITELLM_API_KEY,
        "capabilities": ["文本生成"],
    }
    response = client.post("/api/v1/providers", headers=admin["headers"], json=body)
    assert response.status_code == 422
    assert "vendor" in response.text


def test_litellm_provider_with_unknown_vendor_is_rejected(client, admin) -> None:
    body = {
        "name": "未知厂商",
        "adapter": "litellm",
        "base_url": LITELLM_BASE_URL,
        "api_key": LITELLM_API_KEY,
        "capabilities": ["文本生成"],
        "extra_config": {"vendor": "no-such-vendor"},
    }
    response = client.post("/api/v1/providers", headers=admin["headers"], json=body)
    assert response.status_code == 422
    assert "no-such-vendor" in response.text


def test_litellm_profile_can_be_registered_and_routed(client, admin) -> None:
    provider = _create_provider(client, admin, verify=True)
    profile = _profile(client, admin, provider=provider["code"])
    route = client.post(
        "/api/v1/capabilities/文本生成/route",
        headers=admin["headers"],
        json={"primary_id": profile["id"], "fallback": "自动降级", "reason": "切到 Anthropic"},
    )
    assert route.status_code == 200, route.text
    data = route.json()["data"]
    assert data["routePrimaryId"] == profile["id"]
    assert MODEL_ID in data["routePrimary"]


def test_litellm_provider_is_registered_in_the_runtime_registry(client, admin, db_session) -> None:
    provider = _create_provider(client, admin, verify=True)
    registry = models_service.registry_for_organization(
        db_session, organization_id=admin["organization_id"]
    )
    text_codes = [item.code for item in registry.candidates(Capability.TEXT_GENERATION)]
    assert provider["code"] in text_codes


def test_profile_default_parameters_reach_the_upstream_call(client, admin, db_session) -> None:
    """档案登记的默认参数必须真的生效，并被请求级参数覆盖。"""
    captured: dict = {}

    class _Message:
        content = "第一镜：雨夜。"

    class _Choice:
        message = _Message()
        finish_reason = "stop"

    class _Usage:
        prompt_tokens = 20
        completion_tokens = 8
        total_tokens = 28

    class _Raw:
        choices = [_Choice()]
        usage = _Usage()
        model = MODEL_ID

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw()

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("litellm.completion", fake_completion)
    try:
        provider = _create_provider(client, admin, verify=True)
        _profile(
            client,
            admin,
            provider=provider["code"],
            params={"temperature": 0.3, "max_tokens": 256},
        )
        project = client.post(
            "/api/v1/projects",
            headers=admin["headers"],
            json={"code": f"litellm-{uuid.uuid4().hex[:6]}", "name": "档案默认参数"},
        ).json()["data"]
        response = client.post(
            f"/api/v1/projects/{project['record_id']}/generation/tasks",
            headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
            json={
                "capability": "text_generation",
                "prompt": "写一句冷开场台词",
                "model_code": MODEL_ID,
                "provider_code": provider["code"],
                "parameters": {"temperature": 0.9},
            },
        )
        assert response.status_code == 201, response.text
        task_id = response.json()["data"]["id"]
        task = generation_service.execute_task_now(
            db_session,
            models_service.registry_for_project(db_session, project_id=project["record_id"]),
            generation_service.get_task_or_404(db_session, task_id),
        )
        assert task.status == "succeeded"
    finally:
        monkeypatch.undo()
    # 档案默认温度被请求级覆盖，默认输出上限仍然生效。
    assert captured["temperature"] == 0.9
    assert captured["max_tokens"] == 256


def test_litellm_generation_task_runs_through_the_module(client, admin, db_session) -> None:
    provider = _create_provider(client, admin, verify=True)
    _profile(client, admin, provider=provider["code"])
    project = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"litellm-{uuid.uuid4().hex[:6]}", "name": "LiteLLM 接入"},
    ).json()["data"]
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={
            "capability": "text_generation",
            "prompt": "写一句冷开场台词",
            "model_code": MODEL_ID,
            "provider_code": provider["code"],
            "parameters": {"max_tokens": 512},
        },
    )
    assert response.status_code == 201, response.text
    task_id = response.json()["data"]["id"]
    task = generation_service.execute_task_now(
        db_session,
        models_service.registry_for_project(db_session, project_id=project["record_id"]),
        generation_service.get_task_or_404(db_session, task_id),
    )
    assert task.status == "succeeded"
    assert task.result_payload["text"] == "第一镜：雨夜。"
