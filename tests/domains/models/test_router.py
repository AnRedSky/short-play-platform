"""Model configuration: provider credentials, profiles, routes and snapshot routing."""

import uuid

import httpx
import pytest

from app.domains.models.models import ModelProviderConfig
from app.utils.crypto import decrypt_secret

BASE_URL = "https://gateway.example.com/v1"
API_KEY = "sk-live-abcdefgh1234"


@pytest.fixture(autouse=True)
def remote_provider(monkeypatch: pytest.MonkeyPatch):
    """Point the adapter at a stubbed OpenAI-compatible gateway."""

    png = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA"
        "hKmMIQAAAABJRU5ErkJggg=="
    )

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gateway-text-1"}]})
        if path.endswith("/chat/completions"):
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-1",
                    "choices": [{"message": {"content": "镜头一：雨夜街头，主角回身。"}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
                },
            )
        if path.endswith("/images/generations"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "b64_json": png
                        }
                    ]
                },
            )
        return httpx.Response(404, json={"error": "unknown path"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(
        "app.infrastructure.providers.openai_compatible.get_http_client", lambda: client
    )
    return client


def _create_provider(
    client,
    admin,
    *,
    capabilities: list[str] | None = None,
    api_key: str = API_KEY,
    name: str = "自建网关",
) -> dict:
    body = {
        "name": name,
        "base_url": BASE_URL,
        "api_key": api_key,
        "auth_type": "bearer",
        "capabilities": capabilities or ["文本生成", "图像生成", "语音合成"],
        "region": "境内",
        "quota": "企业额度 · 已用 12%",
        "owner_mode": "企业托管",
        "default_for": ["文本生成"],
    }
    response = client.post("/api/v1/providers", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _profile(client, admin, *, provider: str, license_text: str = "商用可用 · 条款已留档") -> dict:
    body = {
        "provider": provider,
        "model": "gateway-text-1",
        "cap": "文本生成",
        "io_spec": "文本 → 文本",
        "limits": "≤ 8k tokens",
        "price_note": "¥0.01 / 千 token",
        "license": license_text,
        "note": "文本主生产模型",
    }
    response = client.post("/api/v1/model-profiles", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _route(client, admin, primary_id: str, *, backup_id: str = "") -> dict:
    body = {
        "primary_id": primary_id,
        "backup_id": backup_id,
        "fallback": "自动降级 → 通知并保留任务",
        "reason": "文本主模型迁移到自建网关",
    }
    return client.post(
        "/api/v1/capabilities/文本生成/route", headers=admin["headers"], json=body
    )


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"model-{uuid.uuid4().hex[:6]}", "name": "Model Routing Pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _verified_text_model(client, admin) -> tuple[dict, dict]:
    provider = _create_provider(client, admin)
    tested = client.post(
        f"/api/v1/providers/{provider['id']}/test", headers=admin["headers"]
    )
    assert tested.status_code == 200, tested.text
    assert tested.json()["data"]["healthy"] is True
    profile = _profile(client, admin, provider=provider["id"])
    routed = _route(client, admin, profile["id"])
    assert routed.status_code == 200, routed.text
    return provider, profile


def test_provider_credential_is_sealed_and_only_masked(client, admin, db_session) -> None:
    provider = _create_provider(client, admin)

    assert provider["id"] == "PRV-01"
    assert provider["masked"] == "sk-••••••1234"
    assert provider["status"] == "启用"
    assert provider["verifyStatus"] == "未验证"
    assert provider["capabilities"] == "文本生成 / 图像生成 / 语音合成"

    organization_id = admin["organization_id"]
    row = (
        db_session.query(ModelProviderConfig)
        .filter(ModelProviderConfig.organization_id == uuid.UUID(organization_id))
        .one()
    )
    assert row.credential_ciphertext != API_KEY
    assert decrypt_secret(row.credential_ciphertext or "") == API_KEY

    listing = client.get("/api/v1/providers", headers=admin["headers"])
    assert listing.status_code == 200
    body = listing.text
    assert API_KEY not in body
    assert listing.json()["data"][0]["masked"] == "sk-••••••1234"


def test_connectivity_probe_sets_verified_and_route_becomes_available(client, admin) -> None:
    provider, profile = _verified_text_model(client, admin)

    assert profile["id"] == "MP-01"
    assert profile["cap"] == "文本生成"
    assert profile["providerName"] == "自建网关"

    listed = client.get("/api/v1/capabilities", headers=admin["headers"])
    assert listed.status_code == 200, listed.text
    rows = {row["cap"]: row for row in listed.json()["data"]}
    assert rows["文本生成"]["models"] == 1
    assert rows["文本生成"]["routePrimary"] == "MP-01 · gateway-text-1"
    assert rows["文本生成"]["routeMode"] == "单模型"
    assert rows["文本生成"]["implemented"] is True
    # 视频由「多帧合成」、配乐与音效由「音频生成网关」补齐；识别与数字人仍无真实适配器。
    assert rows["视频生成"]["implemented"] is True
    assert rows["音乐生成"]["implemented"] is True
    assert rows["音效生成"]["implemented"] is True
    assert rows["语音识别"]["implemented"] is False
    assert rows["数字人"]["implemented"] is False


def test_model_profile_requires_a_verified_provider(client, admin) -> None:
    provider = _create_provider(client, admin, name="未验证网关")

    response = client.post(
        "/api/v1/model-profiles",
        headers=admin["headers"],
        json={
            "provider": provider["id"],
            "model": "gateway-text-1",
            "cap": "文本生成",
            "io_spec": "文本 → 文本",
            "limits": "≤ 8k tokens",
            "price_note": "¥0.01 / 千 token",
            "license": "商用可用 · 条款已留档",
        },
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["details"]["code"] == "PROVIDER_NOT_VERIFIED"


def test_provider_rejects_a_capability_without_a_real_adapter(client, admin) -> None:
    response = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": "只有视频的网关",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "capabilities": ["视频生成"],
        },
    )
    assert response.status_code == 422, response.text
    assert "视频生成" in response.json()["error"]["message"]


def test_provider_without_declared_capabilities_uses_adapter_defaults(client, admin) -> None:
    """界面只选适配器时不传能力：按适配器可执行的能力全集登记，不落成空配置。"""
    response = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": "多帧合成网关",
            "adapter": "frame_sequence",
            "base_url": BASE_URL,
            "api_key": API_KEY,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["data"]["capabilities"] == "图像生成 / 视频生成"

    text_only = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={"name": "兼容网关", "base_url": BASE_URL, "api_key": API_KEY},
    )
    assert text_only.status_code == 201, text_only.text
    assert "视频生成" not in text_only.json()["data"]["capabilities"]


def test_route_refuses_a_backup_identical_to_primary(client, admin) -> None:
    provider, profile = _verified_text_model(client, admin)

    response = _route(client, admin, profile["id"], backup_id=profile["id"])
    assert response.status_code == 422, response.text
    assert "备选模型需与主模型不同" in response.json()["error"]["message"]


def test_route_refuses_a_model_marked_not_for_primary(client, admin) -> None:
    provider = _create_provider(client, admin, name="降档网关")
    tested = client.post(f"/api/v1/providers/{provider['id']}/test", headers=admin["headers"])
    assert tested.status_code == 200, tested.text
    profile = _profile(
        client, admin, provider=provider["id"], license_text="商用可用 · 不可作主生产"
    )

    response = _route(client, admin, profile["id"])
    assert response.status_code == 422, response.text
    assert "不可作主生产" in response.json()["error"]["message"]


def test_generation_task_snapshots_the_routed_model_and_calls_the_gateway(client, admin) -> None:
    provider, profile = _verified_text_model(client, admin)
    project = _project(client, admin)

    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "text_generation", "prompt": "写一个十秒冷开场。"},
    )
    assert response.status_code == 201, response.text
    task = response.json()["data"]
    assert task["provider_code"] == provider["id"]
    assert task["model_code"] == "gateway-text-1"
    snapshot = task["request_payload"]["model_snapshot"]
    assert snapshot["profile"] == profile["id"]
    assert snapshot["provider"] == provider["id"]

    dispatched = client.post(
        "/api/v1/generation/queue/dispatch?limit=5", headers=admin["headers"]
    )
    assert dispatched.status_code == 200, dispatched.text
    tasks = dispatched.json()["data"]["tasks"]
    assert tasks[0]["status"] == "succeeded"
    assert tasks[0]["result_payload"]["text"].startswith("镜头一")
    assert tasks[0]["result_payload"]["kind"] == "text"


def test_rotating_the_key_invalidates_routing_until_retested(client, admin) -> None:
    provider, _ = _verified_text_model(client, admin)
    rotated = client.patch(
        f"/api/v1/providers/{provider['id']}",
        headers=admin["headers"],
        json={"api_key": "sk-rotated-9999"},
    )
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["data"]["verifyStatus"] == "未验证"
    assert rotated.json()["data"]["masked"] == "sk-••••••9999"

    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "text_generation", "prompt": "写一个十秒冷开场。"},
    )
    assert response.status_code == 409, response.text
    error = response.json()["error"]
    assert error["code"] == "PROVIDER_NOT_CONFIGURED"
    assert "验证" in error["message"]


def test_provider_list_is_scoped_to_the_request_organization(
    client, admin, db_session
) -> None:
    _create_provider(client, admin)

    # A row belonging to a different organization must never surface in this tenant.
    from app.domains.organizations.models import Organization

    other_org = Organization(name="Other Studio", slug=f"other-{uuid.uuid4().hex[:6]}")
    db_session.add(other_org)
    db_session.flush()
    foreign = ModelProviderConfig(
        organization_id=other_org.id,
        code="PRV-99",
        name="外租户供应商",
        adapter="openai_compatible",
        base_url=BASE_URL,
        capabilities=["text_generation"],
        status="启用",
        verify_status="已验证",
    )
    db_session.add(foreign)
    db_session.flush()

    listing = client.get("/api/v1/providers", headers=admin["headers"])
    assert listing.status_code == 200, listing.text
    codes = [row["id"] for row in listing.json()["data"]]
    assert codes == ["PRV-01"]
    tested = client.post("/api/v1/providers/PRV-99/test", headers=admin["headers"])
    assert tested.status_code == 404, tested.text
