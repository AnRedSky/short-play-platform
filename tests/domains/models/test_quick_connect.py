"""一键接入与模型清单：把「连接 + 模型名」这类最小配置跑通。

对标成熟网关的配置口径（LiteLLM 的 model_list、New API 的渠道）：管理员只填
地址、密钥与模型名，连通性验证、模型登记与能力路由由后端补齐；说明、限额、
计费与许可都可以不填。这里守住这条最短路径，避免再退回四五个必填字段。
"""

import uuid

import httpx
import pytest

BASE_URL = "https://gateway.example.com/v1"
API_KEY = "sk-live-abcdefgh1234"


def _handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/models"):
        return httpx.Response(
            200,
            json={"data": [{"id": "gateway-text-1"}, {"id": "gateway-image-1"}]},
        )
    if path.endswith("/chat/completions"):
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-1",
                "choices": [{"message": {"content": "镜头一：雨夜街头。"}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12},
            },
        )
    return httpx.Response(404, json={"error": "unknown path"})


@pytest.fixture(autouse=True)
def gateway(monkeypatch: pytest.MonkeyPatch):
    client = httpx.Client(transport=httpx.MockTransport(_handler))
    monkeypatch.setattr(
        "app.infrastructure.providers.openai_compatible.get_http_client", lambda: client
    )
    return client


def _project(client, admin) -> str:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"qc-{uuid.uuid4().hex[:6]}", "name": "一键接入验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["record_id"]


def test_quick_connect_registers_provider_models_and_routes(client, admin) -> None:
    response = client.post(
        "/api/v1/providers/quick-connect",
        headers=admin["headers"],
        json={
            "name": "自建网关",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "models": [
                {"model": "gateway-text-1", "cap": "文本生成"},
                {"model": "gateway-image-1", "cap": "图像生成"},
            ],
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]

    assert data["verified"] is True
    assert data["provider"]["verifyStatus"] == "已验证"
    assert [item["model"] for item in data["profiles"]] == ["gateway-text-1", "gateway-image-1"]
    assert sorted(data["routes"]) == ["image_generation", "text_generation"]
    # 说明性字段不填也要有可读默认值，不再拦配置。
    text_profile = data["profiles"][0]
    assert text_profile["io"] == "文本 → 文本"
    assert text_profile["limits"] == "未声明"
    assert text_profile["license"] == "遵循上游许可条款"

    capabilities = client.get("/api/v1/capabilities", headers=admin["headers"]).json()["data"]
    routed = {row["code"]: row for row in capabilities}
    assert routed["text_generation"]["routePrimaryId"] == data["profiles"][0]["id"]
    assert routed["image_generation"]["routePrimaryId"] == data["profiles"][1]["id"]


def test_quick_connect_leaves_nothing_behind_when_the_gateway_is_down(
    client, admin, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(500, json={"error": "down"}))
    )
    monkeypatch.setattr(
        "app.infrastructure.providers.openai_compatible.get_http_client", lambda: broken
    )
    response = client.post(
        "/api/v1/providers/quick-connect",
        headers=admin["headers"],
        json={
            "name": "坏网关",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "models": [{"model": "gateway-text-1", "cap": "文本生成"}],
        },
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "PROVIDER_UNAVAILABLE"

    providers = client.get("/api/v1/providers", headers=admin["headers"]).json()["data"]
    assert providers == []
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    assert profiles == []


def test_discover_models_lists_upstream_ids(client, admin) -> None:
    response = client.post(
        "/api/v1/providers/discover-models",
        headers=admin["headers"],
        json={"base_url": BASE_URL, "api_key": API_KEY},
    )
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert body["models"] == ["gateway-text-1", "gateway-image-1"]
    assert body["total"] == 2


def test_profile_metadata_defaults_when_left_empty(client, admin) -> None:
    provider = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": "最小配置网关",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "capabilities": ["文本生成"],
        },
    ).json()["data"]
    tested = client.post(
        f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"]
    )
    assert tested.status_code == 200, tested.text

    profile = client.post(
        "/api/v1/model-profiles",
        headers=admin["headers"],
        json={"provider": provider["code"], "model": "gateway-text-1", "cap": "文本生成"},
    )
    assert profile.status_code == 201, profile.text
    data = profile.json()["data"]
    assert data["io"] == "文本 → 文本"
    assert data["limits"] == "未声明"
    assert data["price"] == "按上游计费（tokens）"
    assert data["license"] == "遵循上游许可条款"


def test_dispatch_resolves_a_model_without_an_explicit_route(client, admin) -> None:
    """没配能力路由也能派发：按能力挑第一个已验证模型，与成熟网关同口径。"""
    provider = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": "兜底路由网关",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "capabilities": ["文本生成"],
        },
    ).json()["data"]
    client.post(f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"])
    client.post(
        "/api/v1/model-profiles",
        headers=admin["headers"],
        json={"provider": provider["code"], "model": "gateway-text-1", "cap": "文本生成"},
    )
    project_id = _project(client, admin)

    created = client.post(
        f"/api/v1/projects/{project_id}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "text_generation", "prompt": "写一句分镜描述"},
    )
    assert created.status_code == 201, created.text
    task = created.json()["data"]
    assert task["model_code"] == "gateway-text-1"
    assert task["provider_code"] == provider["code"]
