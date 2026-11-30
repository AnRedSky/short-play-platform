"""B-38 验收：镜头计划按分镜版本列出，固化以全量镜头契约齐备为准。"""

import uuid
from uuid import UUID

from app.domains.generation.models import GenerationTask


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"plan-{uuid.uuid4().hex[:6]}", "title": "Plan Pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _episode(client, admin, project_id: str, number: int = 1) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": number, "title": f"第 {number} 集"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _storyboard(client, admin, episode_id: str, version: int) -> str:
    response = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=admin["headers"],
        json={"version_number": version},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _shot(client, admin, storyboard_id: str, number: int) -> str:
    response = client.post(
        f"/api/v1/storyboards/{storyboard_id}/shots",
        headers=admin["headers"],
        json={"shot_number": number, "shot_size": "wide", "description": "雨夜街口"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _contract(client, admin, shot_id: str) -> None:
    response = client.post(
        f"/api/v1/shots/{shot_id}/contracts",
        headers=admin["headers"],
        json={"payload": {"duration_seconds": 5, "camera": "static"}},
    )
    assert response.status_code == 201, response.text


def test_plan_freezes_only_when_every_shot_has_contract(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id)
    storyboard_id = _storyboard(client, admin, episode_id, 1)
    first_shot = _shot(client, admin, storyboard_id, 1)
    second_shot = _shot(client, admin, storyboard_id, 2)

    payload = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()
    assert payload["meta"]["total"] == 1
    plan = payload["data"][0]
    assert plan["id"] == "PP-1-v1"
    assert plan["version"] == "v1"
    assert plan["scope"] == "第 1 集"
    assert plan["shots"] == 2
    assert plan["tasks"] == 0
    assert plan["frozen"] == "—"
    assert plan["status"] == "编排中"

    _contract(client, admin, first_shot)
    partial = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()
    assert partial["data"][0]["status"] == "编排中"

    _contract(client, admin, second_shot)
    frozen = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()
    assert frozen["data"][0]["status"] == "已固化"
    assert frozen["data"][0]["frozen"] != "—"

    db_session.add(
        GenerationTask(
            project_id=UUID(project_id),
            capability="video_generation",
            idempotency_key=f"plan-{uuid.uuid4().hex[:8]}",
            request_payload={"shot_id": first_shot},
        )
    )
    db_session.commit()
    counted = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()
    assert counted["data"][0]["tasks"] == 1


def test_plan_lists_each_storyboard_version_and_rejects_unknown_project(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 2)
    _storyboard(client, admin, episode_id, 1)
    _storyboard(client, admin, episode_id, 2)

    payload = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()
    assert [row["id"] for row in payload["data"]] == ["PP-2-v2", "PP-2-v1"]

    missing = "00000000-0000-0000-0000-000000000000"
    denied = client.get(
        f"/api/v1/projects/{missing}/storyboard-plans", headers=admin["headers"]
    )
    assert denied.status_code == 404
