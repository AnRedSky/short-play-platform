"""B-38 验收：镜头计划按分镜版本列出，固化需契约齐备并留下固化事件。"""

import uuid
from decimal import Decimal
from uuid import UUID

from app.domains.creation.models import Shot
from app.domains.generation.models import GenerationTask, UsageRecord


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


def test_freeze_requires_full_contracts_and_records_the_event(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id)
    storyboard_id = _storyboard(client, admin, episode_id, 1)
    first_shot = _shot(client, admin, storyboard_id, 1)
    second_shot = _shot(client, admin, storyboard_id, 2)

    plan = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"][0]
    assert plan["id"] == "PP-1-v1"
    assert plan["record_id"] == storyboard_id
    assert plan["scope"] == "第 1 集"
    assert plan["shots"] == 2
    assert plan["contracted"] == 0
    assert plan["tasks"] == 0
    assert plan["frozen"] == "—"
    assert plan["status"] == "编排中"

    _contract(client, admin, first_shot)
    incomplete = client.post(
        f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
    )
    assert incomplete.status_code == 422
    assert incomplete.json()["error"]["code"] == "shot_contract_incomplete"
    assert incomplete.json()["error"]["details"]["missing"] == 1

    _contract(client, admin, second_shot)
    frozen = client.post(
        f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
    )
    assert frozen.status_code == 200, frozen.text
    assert frozen.json()["data"]["status"] == "已固化"
    assert frozen.json()["data"]["locked_at"]

    listed = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"][0]
    assert listed["status"] == "已固化"
    assert listed["frozen"] != "—"
    assert listed["contracted"] == 2

    repeated = client.post(
        f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
    )
    assert repeated.status_code == 409
    assert repeated.json()["error"]["code"] == "storyboard_already_locked"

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
    ).json()["data"][0]
    assert counted["tasks"] == 1


def test_empty_plan_and_unknown_project_are_refused(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 2)
    empty_storyboard = _storyboard(client, admin, episode_id, 1)
    empty = client.post(
        f"/api/v1/storyboards/{empty_storyboard}/freeze", headers=admin["headers"]
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "storyboard_empty"

    missing = "00000000-0000-0000-0000-000000000000"
    denied = client.post(f"/api/v1/storyboards/{missing}/freeze", headers=admin["headers"])
    assert denied.status_code == 404


def test_plan_version_can_seed_the_next_version(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 4)
    storyboard_id = _storyboard(client, admin, episode_id, 1)
    first = _shot(client, admin, storyboard_id, 1)
    second = _shot(client, admin, storyboard_id, 2)

    premature = client.post(
        f"/api/v1/storyboards/{storyboard_id}/versions", headers=admin["headers"]
    )
    assert premature.status_code == 409
    assert premature.json()["error"]["code"] == "plan_not_frozen"

    _contract(client, admin, first)
    _contract(client, admin, second)
    assert (
        client.post(
            f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
        ).status_code
        == 200
    )
    created = client.post(
        f"/api/v1/storyboards/{storyboard_id}/versions", headers=admin["headers"]
    )
    assert created.status_code == 201, created.text
    clone = created.json()["data"]
    assert clone["version"] == "v2"
    assert clone["shots"] == 2
    assert clone["contracted"] == 2
    assert clone["status"] == "编排中"

    plans = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"]
    assert [row["id"] for row in plans] == ["PP-4-v2", "PP-4-v1"]
    assert plans[0]["status"] == "编排中"
    assert plans[0]["missing"] == "—"
    assert plans[0]["tasks"] == 0


def test_dispatch_requires_a_frozen_plan(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 5)
    storyboard_id = _storyboard(client, admin, episode_id, 1)
    shot_id = _shot(client, admin, storyboard_id, 1)
    _contract(client, admin, shot_id)

    def enqueue() -> object:
        headers = dict(admin["headers"])
        headers["Idempotency-Key"] = uuid.uuid4().hex
        return client.post(
            f"/api/v1/projects/{project_id}/generation/tasks",
            headers=headers,
            json={
                "capability": "text_generation",
                "prompt": "按计划派发镜头",
                "provider_code": "mock",
                "model_code": "mock-text-1",
                "shot_id": shot_id,
            },
        )

    blocked = enqueue()
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "plan_not_frozen"

    assert (
        client.post(
            f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
        ).status_code
        == 200
    )
    accepted = enqueue()
    assert accepted.status_code == 201, accepted.text
    payload = accepted.json()["data"]["request_payload"]
    assert payload["shot_id"] == shot_id
    assert payload["storyboard_id"] == storyboard_id
    assert payload["plan_version"] == 1

    task_id = UUID(accepted.json()["data"]["id"])
    db_session.add(
        UsageRecord(
            task_id=task_id,
            project_id=UUID(project_id),
            provider_code="mock",
            model_code="mock-text-1",
            capability="text_generation",
            unit="call",
            quantity=1,
            estimated_amount=Decimal("3.50"),
        )
    )
    db_session.commit()
    billed = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"][0]
    assert billed["tasks"] == 1
    assert billed["cost"] == "¥3.50"


def test_plan_versions_can_be_compared(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 6)
    base_id = _storyboard(client, admin, episode_id, 1)
    shot_id = _shot(client, admin, base_id, 1)
    second_base = _shot(client, admin, base_id, 2)
    _contract(client, admin, shot_id)
    _contract(client, admin, second_base)
    assert (
        client.post(f"/api/v1/storyboards/{base_id}/freeze", headers=admin["headers"]).status_code
        == 200
    )
    clone = client.post(
        f"/api/v1/storyboards/{base_id}/versions", headers=admin["headers"]
    ).json()["data"]
    clone_id = clone["id"]

    clone_shots = client.get(
        f"/api/v1/storyboards/{clone_id}/shots", headers=admin["headers"]
    ).json()["data"]
    first_clone = next(row for row in clone_shots if row["shot_number"] == 1)
    shot_row = db_session.get(Shot, UUID(first_clone["id"]))
    shot_row.duration_seconds = 9
    db_session.commit()
    _shot(client, admin, clone_id, 3)

    diff = client.get(
        f"/api/v1/storyboards/{clone_id}/diff?base={base_id}", headers=admin["headers"]
    )
    assert diff.status_code == 200, diff.text
    data = diff.json()["data"]
    assert data["base_version"] == "v1"
    assert data["version"] == "v2"
    assert data["shots"]["added"] == [3]
    assert data["shots"]["changed"] == [{"shot": 1, "fields": ["时长"]}]
    assert data["contracts"]["changed"] == 0
    assert data["contracts"]["missing"] == [3]
    assert data["summary"].startswith("镜头 +1 −0 改1")

    other_episode = _episode(client, admin, project_id, 7)
    foreign = _storyboard(client, admin, other_episode, 1)
    mismatch = client.get(
        f"/api/v1/storyboards/{clone_id}/diff?base={foreign}", headers=admin["headers"]
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "plan_version_mismatch"


def test_contracts_can_be_backfilled_from_the_previous_version(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 8)
    base_id = _storyboard(client, admin, episode_id, 1)
    first = _shot(client, admin, base_id, 1)
    second = _shot(client, admin, base_id, 2)
    _contract(client, admin, first)
    _contract(client, admin, second)
    assert (
        client.post(f"/api/v1/storyboards/{base_id}/freeze", headers=admin["headers"]).status_code
        == 200
    )

    next_version = _storyboard(client, admin, episode_id, 2)
    _shot(client, admin, next_version, 1)
    _shot(client, admin, next_version, 9)

    backfilled = client.post(
        f"/api/v1/storyboards/{next_version}/contracts/backfill", headers=admin["headers"]
    )
    assert backfilled.status_code == 200, backfilled.text
    data = backfilled.json()["data"]
    assert data["created"] == 2
    assert data["from_previous"] == 1
    assert data["drafted"] == 1
    assert data["remaining"] == "—"

    plan = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"]
    row = next(r for r in plan if r["record_id"] == next_version)
    assert row["contracted"] == 2
    assert row["missing"] == "—"

    assert (
        client.post(
            f"/api/v1/storyboards/{next_version}/freeze", headers=admin["headers"]
        ).status_code
        == 200
    )
    frozen = client.post(
        f"/api/v1/storyboards/{next_version}/contracts/backfill", headers=admin["headers"]
    )
    assert frozen.status_code == 409
    assert frozen.json()["error"]["code"] == "plan_already_frozen"


def test_unfreeze_needs_reason_and_approval(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 9)
    storyboard_id = _storyboard(client, admin, episode_id, 1)
    shot_id = _shot(client, admin, storyboard_id, 1)
    _contract(client, admin, shot_id)
    assert (
        client.post(
            f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
        ).status_code
        == 200
    )

    short_reason = client.post(
        f"/api/v1/storyboards/{storyboard_id}/unfreeze-requests",
        headers=admin["headers"],
        json={"reason": "改"},
    )
    assert short_reason.status_code == 422

    created = client.post(
        f"/api/v1/storyboards/{storyboard_id}/unfreeze-requests",
        headers=admin["headers"],
        json={"reason": "第 1 镜机位与剧本不符，需要重新排"},
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["data"]["id"]
    assert created.json()["data"]["status"] == "待审批"

    duplicate = client.post(
        f"/api/v1/storyboards/{storyboard_id}/unfreeze-requests",
        headers=admin["headers"],
        json={"reason": "再提一次"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "unfreeze_pending"

    plan = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"][0]
    assert plan["unfreeze"] == "解冻待审批"
    assert plan["status"] == "已固化"

    approved = client.post(
        f"/api/v1/storyboard-unfreeze-requests/{request_id}/decision",
        headers=admin["headers"],
        json={"approve": True, "note": "同意重排"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["status"] == "已通过"

    reopened = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"][0]
    assert reopened["status"] == "编排中"
    assert reopened["frozen"] == "—"
    assert reopened["unfreeze"] == "解冻已通过"

    again = client.post(
        f"/api/v1/storyboard-unfreeze-requests/{request_id}/decision",
        headers=admin["headers"],
        json={"approve": True},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "unfreeze_closed"


def test_rejected_unfreeze_keeps_the_plan_frozen(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 10)
    storyboard_id = _storyboard(client, admin, episode_id, 1)
    shot_id = _shot(client, admin, storyboard_id, 1)
    _contract(client, admin, shot_id)
    assert (
        client.post(
            f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
        ).status_code
        == 200
    )
    request_id = client.post(
        f"/api/v1/storyboards/{storyboard_id}/unfreeze-requests",
        headers=admin["headers"],
        json={"reason": "想调整节奏"},
    ).json()["data"]["id"]
    rejected = client.post(
        f"/api/v1/storyboard-unfreeze-requests/{request_id}/decision",
        headers=admin["headers"],
        json={"approve": False, "note": "先按现版推进"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["status"] == "已驳回"
    plan = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()["data"][0]
    assert plan["status"] == "已固化"
    assert plan["unfreeze"] == "解冻已驳回"


def test_plan_lists_every_storyboard_version(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id, 3)
    _storyboard(client, admin, episode_id, 1)
    _storyboard(client, admin, episode_id, 2)
    payload = client.get(
        f"/api/v1/projects/{project_id}/storyboard-plans", headers=admin["headers"]
    ).json()
    assert [row["id"] for row in payload["data"]] == ["PP-3-v2", "PP-3-v1"]
