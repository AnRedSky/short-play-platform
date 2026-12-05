"""获取模型：拉取上游清单、比对三态、按自动识别结果写回，并可补齐能力路由。

上游有新模型时按能力与名称自动登记，已登记的模型不重复建，也不因为上游下架而
自动删除。
"""

import uuid

import httpx
import pytest

BASE_URL = "https://gateway.example.com/v1"
API_KEY = "sk-live-abcdefgh1234"
UPSTREAM = ["gateway-text-1", "gateway-text-2"]


@pytest.fixture(autouse=True)
def gateway(monkeypatch: pytest.MonkeyPatch):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": model} for model in UPSTREAM]})
        return httpx.Response(404, json={"error": "unknown path"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(
        "app.infrastructure.providers.openai_compatible.get_http_client", lambda: client
    )
    return client


def _provider(client, admin, *, models: list[str] | None = None) -> dict:
    provider = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": f"清单网关-{uuid.uuid4().hex[:4]}",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "capabilities": ["文本生成"],
        },
    ).json()["data"]
    client.post(f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"])
    for model in models or []:
        client.post(
            "/api/v1/model-profiles",
            headers=admin["headers"],
            json={"provider": provider["code"], "model": model, "cap": "文本生成"},
        )
    return provider


def test_preview_splits_upstream_into_new_and_known(client, admin) -> None:
    provider = _provider(client, admin, models=["gateway-text-1", "retired-model"])
    preview = client.get(
        f"/api/v1/providers/{provider['code']}/model-preview", headers=admin["headers"]
    )
    assert preview.status_code == 200, preview.text
    data = preview.json()["data"]
    assert data["upstream"] == UPSTREAM
    assert data["known"] == ["gateway-text-1", "retired-model"]
    assert data["new"] == ["gateway-text-2"]
    # 上游已下架的不自动删除，只提示。
    assert data["missing"] == ["retired-model"]


def test_sync_skips_registered_models_and_fills_the_route(client, admin) -> None:
    provider = _provider(client, admin, models=["gateway-text-1"])
    response = client.post(
        f"/api/v1/providers/{provider['code']}/sync-models",
        headers=admin["headers"],
        json={"models": ["gateway-text-1", "gateway-text-2"], "cap": "文本生成"},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert [item["model"] for item in data["created"]] == ["gateway-text-2"]
    assert data["skipped"] == ["gateway-text-1"]
    assert data["routes"] == ["text_generation"]

    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    assert sorted(item["model"] for item in profiles) == ["gateway-text-1", "gateway-text-2"]
    capabilities = client.get("/api/v1/capabilities", headers=admin["headers"]).json()["data"]
    routed = {row["code"]: row for row in capabilities}
    assert routed["text_generation"]["routePrimaryId"] == data["created"][0]["id"]


def test_route_note_can_be_empty(client, admin) -> None:
    _provider(client, admin, models=["gateway-text-1"])
    primary = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"][0]
    response = client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": primary["id"], "fallback": "无"},
    )
    assert response.status_code == 200, response.text
    capabilities = client.get("/api/v1/capabilities", headers=admin["headers"]).json()["data"]
    routed = {row["code"]: row for row in capabilities}
    assert routed["text_generation"]["routePrimaryId"] == primary["id"]
    assert routed["text_generation"]["routeReason"] == ""


def test_sync_does_not_override_an_existing_route(client, admin) -> None:
    first = _provider(client, admin, models=["gateway-text-1"])
    primary = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"][0]
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": primary["id"], "fallback": "无", "reason": "人工指定主模型"},
    )
    second = client.post(
        "/api/v1/providers/quick-connect",
        headers=admin["headers"],
        json={
            "name": "第二个网关",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "cap": "文本生成",
            "models": [{"model": "gateway-text-2"}],
        },
    ).json()["data"]
    assert second["routes"] == []
    capabilities = client.get("/api/v1/capabilities", headers=admin["headers"]).json()["data"]
    routed = {row["code"]: row for row in capabilities}
    assert routed["text_generation"]["routePrimaryId"] == primary["id"]
    assert first["code"] != second["provider"]["code"]


def test_auto_route_fills_capabilities_that_only_have_models(client, admin) -> None:
    provider = _provider(client, admin, models=["gateway-text-1"])
    capabilities = client.get("/api/v1/capabilities", headers=admin["headers"]).json()["data"]
    assert {row["code"]: row for row in capabilities}["text_generation"]["routePrimaryId"] == ""

    filled = client.post("/api/v1/capabilities/auto-route", headers=admin["headers"])
    assert filled.status_code == 200, filled.text
    data = filled.json()["data"]
    assert [item["capability"] for item in data["filled"]] == ["text_generation"]
    assert data["filled"][0]["model"] == "gateway-text-1"

    again = client.post("/api/v1/capabilities/auto-route", headers=admin["headers"])
    assert again.json()["data"]["filled"] == []
    assert provider["code"]


def test_provider_list_shows_how_many_models_are_registered(client, admin) -> None:
    _provider(client, admin, models=["gateway-text-1", "gateway-text-2"])
    providers = client.get("/api/v1/providers", headers=admin["headers"]).json()["data"]
    assert providers[0]["models"] == 2


def test_sync_without_cap_infers_model_classification(client, admin) -> None:
    provider = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "name": f"多能力网关-{uuid.uuid4().hex[:4]}",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "capabilities": ["文本生成", "嵌入式"],
        },
    ).json()["data"]
    client.post(f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"])
    response = client.post(
        f"/api/v1/providers/{provider['code']}/sync-models",
        headers=admin["headers"],
        json={
            "models": ["gateway-text-1", "text-embedding-3-small"],
            "auto_route": True,
        },
    )
    assert response.status_code == 200, response.text
    created = {item["model"]: item for item in response.json()["data"]["created"]}
    assert created["gateway-text-1"]["capability"] == "text_generation"
    assert created["text-embedding-3-small"]["capability"] == "embedding"
    assert created["text-embedding-3-small"]["cap"] == "嵌入式"
    assert sorted(response.json()["data"]["routes"]) == ["embedding", "text_generation"]
