"""S6·AUD-11 验收：口型同步是独立能力，不再落到视频生成，计费单位按秒。"""

import uuid

from app.domains.generation.service import resolve_capability
from app.infrastructure.providers.base import Capability


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"lip-{uuid.uuid4().hex[:6]}", "name": "口型能力验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _create_task(client, admin, project_id: str, capability: str) -> dict:
    headers = dict(admin["headers"])
    headers["Idempotency-Key"] = uuid.uuid4().hex
    return client.post(
        f"/api/v1/projects/{project_id}/generation/tasks",
        headers=headers,
        json={
            "capability": capability,
            "prompt": "口型校验 · 第 1 集",
            "parameters": {"episode_number": 1, "kind_label": "口型校验"},
            "model_code": "",
            "provider_code": "",
            "max_attempts": 3,
        },
    )


def test_lip_sync_is_its_own_capability() -> None:
    assert resolve_capability("lip_sync") is Capability.LIP_SYNC
    assert Capability.LIP_SYNC != Capability.VIDEO_GENERATION


def test_capability_dictionary_lists_lip_sync_with_second_unit(client, admin) -> None:
    rows = client.get("/api/v1/capabilities", headers=admin["headers"]).json()["data"]
    lip = next(row for row in rows if row["code"] == "lip_sync")
    assert lip["cap"] == "口型同步"
    assert lip["unit"] == "秒"
    assert lip["io"] == "视频 + 音频 → 视频"
    # 未接入适配器时如实标为未实现，并禁止降级执行，不能假装成视频生成。
    assert lip["implemented"] is False
    assert lip["degrade_policy"] == "forbidden"


def test_lip_sync_task_is_not_queued_as_video_generation(client, admin) -> None:
    project = _project(client, admin)
    response = _create_task(client, admin, project["record_id"], "lip_sync")
    assert response.status_code == 409, response.text
    error = response.json()["error"]
    assert error["code"] == "CAPABILITY_NOT_INTEGRATED"
    assert error["details"]["capability"] == "lip_sync"
    assert error["details"]["capability_label"] == "口型同步"
    assert error["details"]["degrade_policy"] == "forbidden"
    assert "口型同步" in error["message"]
