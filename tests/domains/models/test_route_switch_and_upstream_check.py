"""换主模型前的预览与上游巡检：都先看清影响，再决定是否写库。

换主模型：展示当前主模型、同能力备选与受影响执行中任务数，提交仍走路由接口。
上游巡检：批量拉上游清单，只记录待新增与待移除，不改动已登记档案。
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
            "name": f"巡检网关-{uuid.uuid4().hex[:4]}",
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


def test_route_impact_shows_current_primary_and_alternatives(client, admin) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1", "gateway-text-2"])
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    first, second = profiles[0], profiles[1]
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": first["id"], "fallback": "无", "reason": "初始主模型"},
    )

    impact = client.get(
        f"/api/v1/model-profiles/{second['id']}/route-impact", headers=admin["headers"]
    )
    assert impact.status_code == 200, impact.text
    data = impact.json()["data"]
    assert data["unchanged"] is False
    assert data["capability"] == "text_generation"
    assert data["currentPrimary"]["id"] == first["id"]
    assert data["target"]["id"] == second["id"]
    assert [item["id"] for item in data["alternatives"]] == [first["id"]]
    assert data["activeTasks"] == 0
    assert provider["code"] == data["target"]["provider"]


def test_route_impact_reports_that_the_target_is_already_primary(client, admin) -> None:
    _provider_with_models(client, admin, ["gateway-text-1"])
    profile = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"][0]
    client.post(
        "/api/v1/capabilities/text_generation/route",
        headers=admin["headers"],
        json={"primary_id": profile["id"], "fallback": "无", "reason": "初始主模型"},
    )
    impact = client.get(
        f"/api/v1/model-profiles/{profile['id']}/route-impact", headers=admin["headers"]
    ).json()["data"]
    assert impact["unchanged"] is True


def test_route_impact_refuses_a_disabled_profile(client, admin) -> None:
    _provider_with_models(client, admin, ["gateway-text-1"])
    profile = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"][0]
    client.patch(
        f"/api/v1/model-profiles/{profile['id']}",
        headers=admin["headers"],
        json={"status": "停用"},
    )
    response = client.get(
        f"/api/v1/model-profiles/{profile['id']}/route-impact", headers=admin["headers"]
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["details"]["code"] == "PROFILE_DISABLED"


def test_upstream_check_records_pending_models_without_touching_profiles(client, admin) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    result = client.post("/api/v1/providers/upstream-check", headers=admin["headers"])
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    checked = {item["provider"]: item for item in data["checked"]}
    assert checked[provider["code"]]["pendingAdd"] == ["gateway-text-2"]
    assert checked[provider["code"]]["pendingRemove"] == []
    assert data["checkedAt"] != "—"

    # 巡检不写档案：档案数不变。
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    assert [item["model"] for item in profiles] == ["gateway-text-1"]

    # 供应商行据此给出待新增/待移除数量。
    row = client.get("/api/v1/providers", headers=admin["headers"]).json()["data"][0]
    assert row["models"] == 1
    assert row["pendingAdd"] == 1
    assert row["pendingRemove"] == 0
    assert row["upstreamCheckedAt"] != "—"


def test_upstream_check_reports_missing_models_as_pending_remove(client, admin) -> None:
    provider = _provider_with_models(client, admin, ["retired-model"])
    data = client.post("/api/v1/providers/upstream-check", headers=admin["headers"]).json()["data"]
    checked = {item["provider"]: item for item in data["checked"]}
    assert checked[provider["code"]]["pendingRemove"] == ["retired-model"]
    assert checked[provider["code"]]["pendingAdd"] == UPSTREAM

    row = client.get("/api/v1/providers", headers=admin["headers"]).json()["data"][0]
    assert row["pendingRemove"] == 1


def test_upstream_check_skips_disabled_providers(client, admin) -> None:
    provider = _provider_with_models(client, admin, ["gateway-text-1"])
    client.patch(
        f"/api/v1/providers/{provider['code']}",
        headers=admin["headers"],
        json={"status": "停用"},
    )
    data = client.post("/api/v1/providers/upstream-check", headers=admin["headers"]).json()["data"]
    assert data["checked"] == []
    assert data["skipped"] == [provider["code"]]
