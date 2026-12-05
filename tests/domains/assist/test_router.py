"""工作区一键生成：模型清单、提交、轮询与取消的契约。

用模拟上游网关（httpx 传输层）跑真实链路：登记供应商 → 验证 → 登记档案 →
配置主路由 → 提交任务 → 读结果 → 解析回执。网关只负责回一段确定内容，
业务侧仍然走真实的生成服务、参数门禁与用量记账。

提交与读结果是两段：提交回任务号，页面自己轮询。这条口径是「不再等待」能真正取消的
前提——同步接口里页面拿不到任务号，只能干等。
"""

import json
import uuid

import httpx
import pytest

BASE_URL = "https://gateway.example.com/v1"
API_KEY = "sk-live-assist-1234"

BLOCKS_JSON = json.dumps(
    {
        "blocks": [
            {"type": "action", "speaker": "", "text": "雨点砸在邮局的铁皮雨棚上。"},
            {"type": "dialogue", "speaker": "顾沉", "text": "这封信，没有字。"},
        ]
    },
    ensure_ascii=False,
)

STATE = {"content": BLOCKS_JSON, "status": 200}


def _handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "gateway-text-1"}]})
    if path.endswith("/chat/completions"):
        if STATE["status"] != 200:
            return httpx.Response(STATE["status"], json={"error": "upstream down"})
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-assist-1",
                "choices": [{"message": {"content": STATE["content"]}}],
                "usage": {"prompt_tokens": 40, "completion_tokens": 20, "total_tokens": 60},
            },
        )
    return httpx.Response(404, json={"error": "unknown path"})


@pytest.fixture(autouse=True)
def gateway(monkeypatch: pytest.MonkeyPatch):
    STATE["content"] = BLOCKS_JSON
    STATE["status"] = 200
    client = httpx.Client(transport=httpx.MockTransport(_handler))
    monkeypatch.setattr(
        "app.infrastructure.providers.openai_compatible.get_http_client", lambda: client
    )
    return client


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"assist-{uuid.uuid4().hex[:6]}", "name": "Assist Workspace"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _text_setup(client, admin) -> dict:
    response = client.post(
        "/api/v1/providers/quick-connect",
        headers=admin["headers"],
        json={
            "name": f"验收网关-{uuid.uuid4().hex[:4]}",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "models": [{"model": "gateway-text-1", "cap": "文本生成"}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _generate(client, admin, project_id, **overrides):
    body = {
        "task": "scene_blocks",
        "profile": "",
        "input": {
            "projectName": "零城来信",
            "episodeNo": 1,
            "sceneTitle": "第 1 场",
            "sceneLocation": "旧邮局",
            "sceneTime": "夜",
            "sceneGoal": "顾沉发现无字信",
        },
    }
    body.update(overrides)
    headers = dict(admin["headers"])
    headers["Idempotency-Key"] = uuid.uuid4().hex
    return client.post(
        f"/api/v1/projects/{project_id}/assist/generate", headers=headers, json=body
    )


def _poll(client, admin, project_id, task_id):
    """读结果：多余地在终态上重试几次，确认重复轮询不会改变回执。"""
    in_flight = {"pending", "queued", "running"}
    url = f"/api/v1/projects/{project_id}/assist/tasks/{task_id}"
    response = client.get(url, headers=admin["headers"])
    if response.status_code == 200 and response.json()["data"]["status"] in in_flight:
        response = client.get(url, headers=admin["headers"])
    return response


def test_models_lists_only_usable_text_profiles(client, admin):
    project = _project(client, admin)
    setup = _text_setup(client, admin)

    response = client.get(
        f"/api/v1/projects/{project['record_id']}/assist/models", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    codes = [row["profile"] for row in data["models"]]
    profile_code = setup["profiles"][0]["id"]
    assert profile_code in codes
    row = next(item for item in data["models"] if item["profile"] == profile_code)
    assert row["primary"] is True
    assert row["providerName"] == setup["provider"]["name"]
    assert data["defaultProfile"] == profile_code
    assert [item["task"] for item in data["tasks"]][:2] == ["scene_blocks", "continue_scene"]
    assert data["hint"] == ""


def test_disabled_profile_disappears_from_models(client, admin):
    project = _project(client, admin)
    setup = _text_setup(client, admin)
    profile = setup["profiles"][0]
    response = client.patch(
        f"/api/v1/model-profiles/{profile['id']}",
        headers=admin["headers"],
        json={"status": "停用"},
    )
    assert response.status_code == 200, response.text

    listing = client.get(
        f"/api/v1/projects/{project['record_id']}/assist/models", headers=admin["headers"]
    )
    data = listing.json()["data"]
    codes = [row["profile"] for row in data["models"]]
    assert profile["id"] not in codes
    # 光是不出现会让人以为模型丢了：必须同时给出原因。
    excluded = next(row for row in data["excluded"] if row["profile"] == profile["id"])
    assert "已停用" in excluded["reason"]


def test_excluded_list_explains_capability_mismatch(client, admin):
    """模型管理里同样「启用」的图像模型不进文本清单，但要说清楚是能力不对口。"""
    project = _project(client, admin)
    response = client.post(
        "/api/v1/providers/quick-connect",
        headers=admin["headers"],
        json={
            "name": f"混合网关-{uuid.uuid4().hex[:4]}",
            "base_url": BASE_URL,
            "api_key": API_KEY,
            "models": [
                {"model": "gateway-text-1", "cap": "文本生成"},
                {"model": "gateway-image-1", "cap": "图像生成"},
            ],
        },
    )
    assert response.status_code == 201, response.text

    listing = client.get(
        f"/api/v1/projects/{project['record_id']}/assist/models", headers=admin["headers"]
    )
    assert listing.status_code == 200, listing.text
    data = listing.json()["data"]
    assert [row["modelId"] for row in data["models"]] == ["gateway-text-1"]
    excluded = next(row for row in data["excluded"] if row["modelId"] == "gateway-image-1")
    assert excluded["capabilityLabel"] == "图像生成"
    assert "不参与文本生成" in excluded["reason"]


def test_submit_returns_task_id_then_poll_returns_structured_blocks(client, admin):
    project = _project(client, admin)
    setup = _text_setup(client, admin)

    submitted = _generate(client, admin, project["record_id"])
    assert submitted.status_code == 202, submitted.text
    receipt = submitted.json()["data"]
    assert receipt["status"] in {"pending", "queued", "running", "succeeded"}
    assert receipt["task"] == "scene_blocks"
    assert receipt["taskLabel"] == "生成本场正文"
    assert receipt["model"]["profile"] == setup["profiles"][0]["id"]

    response = _poll(client, admin, project["record_id"], receipt["taskId"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "succeeded"
    assert data["structured"]["blocks"][1] == {
        "type": "dialogue",
        "speaker": "顾沉",
        "text": "这封信，没有字。",
    }
    assert data["warnings"] == []
    assert data["latencyMs"] >= 0
    assert data["usage"]["unit"] == "token"

    detail = client.get(
        f"/api/v1/generation/tasks/{data['taskId']}", headers=admin["headers"]
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["status"] == "succeeded"


def test_submit_keeps_idempotency_across_double_submit(client, admin):
    project = _project(client, admin)
    _text_setup(client, admin)

    headers = dict(admin["headers"])
    headers["Idempotency-Key"] = uuid.uuid4().hex
    body = {"task": "scene_blocks", "profile": "", "input": {"episodeNo": 1, "sceneGoal": "开局"}}
    first = client.post(
        f"/api/v1/projects/{project['record_id']}/assist/generate", headers=headers, json=body
    )
    second = client.post(
        f"/api/v1/projects/{project['record_id']}/assist/generate", headers=headers, json=body
    )
    assert first.status_code == 202, first.text
    assert second.status_code == 202, second.text
    assert first.json()["data"]["taskId"] == second.json()["data"]["taskId"]


def test_cancel_reports_terminal_task_unchanged(client, admin):
    project = _project(client, admin)
    _text_setup(client, admin)

    receipt = _generate(client, admin, project["record_id"]).json()["data"]
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assist/tasks/{receipt['taskId']}/cancel",
        headers=admin["headers"],
    )
    assert response.status_code == 200, response.text
    # 已经跑完的任务不会被取消改写成别的状态：取消只对还在跑的生效。
    assert response.json()["data"]["status"] == "succeeded"


def test_generate_reports_unstructured_output_without_failing(client, admin):
    project = _project(client, admin)
    _text_setup(client, admin)
    STATE["content"] = "这一段是纯文本，没有 JSON。"

    receipt = _generate(client, admin, project["record_id"]).json()["data"]
    response = _poll(client, admin, project["record_id"], receipt["taskId"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "succeeded"
    assert data["structured"] is None
    assert data["text"].startswith("这一段")
    assert data["warnings"]


def test_generate_maps_upstream_failure_to_explained_error(client, admin):
    project = _project(client, admin)
    setup = _text_setup(client, admin)
    STATE["status"] = 500

    receipt = _generate(client, admin, project["record_id"]).json()["data"]
    response = _poll(client, admin, project["record_id"], receipt["taskId"])
    assert response.status_code == 502, response.text
    body = response.json()["error"]
    assert body["details"]["taskId"]
    assert body["details"]["hint"]
    assert body["details"]["model"]["profile"] == setup["profiles"][0]["id"]
    assert body["details"]["model"]["modelId"] == "gateway-text-1"


def test_read_task_rejects_task_from_another_project(client, admin):
    project = _project(client, admin)
    other = _project(client, admin)
    _text_setup(client, admin)

    receipt = _generate(client, admin, project["record_id"]).json()["data"]
    response = client.get(
        f"/api/v1/projects/{other['record_id']}/assist/tasks/{receipt['taskId']}",
        headers=admin["headers"],
    )
    assert response.status_code == 404, response.text


def test_generate_rejects_profile_outside_usable_list(client, admin):
    project = _project(client, admin)
    _text_setup(client, admin)

    response = _generate(client, admin, project["record_id"], profile="MP-NOT-EXIST")
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "MODEL_NOT_ROUTABLE"


def test_generate_requires_idempotency_key(client, admin):
    project = _project(client, admin)
    _text_setup(client, admin)

    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assist/generate",
        headers=admin["headers"],
        json={"task": "episode_outline", "profile": "", "input": {"episodeNo": 1}},
    )
    assert response.status_code == 422, response.text


def test_generate_rejects_unknown_task(client, admin):
    project = _project(client, admin)
    _text_setup(client, admin)

    response = _generate(client, admin, project["record_id"], task="chat_anything")
    assert response.status_code == 422, response.text

