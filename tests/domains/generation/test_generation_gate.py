"""S4·SBD-08 与 VID-08：生成参数继承与提交前门禁共用同一入口。

参数按「项目默认 < 镜级覆盖 < 请求显式」合并，来源随任务一起留痕；五项门禁一次判完，
失败时把全部不通过的项逐条返回，避免修一条再报一条。
"""

import uuid
from decimal import Decimal

from app.domains.generation.models import GenerationTask, UsageRecord
from app.domains.projects.models import Project


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"gate-{uuid.uuid4().hex[:6]}", "title": "门禁验收", "episodes": 1},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _episode(client, admin, project_id: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集", "synopsis": ""},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _storyboard(client, admin, episode_id: str, *, freeze: bool) -> dict:
    created = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1, "note": "门禁用分镜"},
    )
    assert created.status_code == 201, created.text
    board = created.json()["data"]
    shot_created = client.post(
        f"/api/v1/storyboards/{board['id']}/shots",
        headers=admin["headers"],
        json={
            "shot_number": 1,
            "shot_size": "medium",
            "description": "雨夜邮局门口，林夏推门",
            "duration_seconds": 5,
            "prompt": "雨夜，冷色调，推镜",
        },
    )
    assert shot_created.status_code == 201, shot_created.text
    shot = shot_created.json()["data"]
    # 固化要求每镜都有契约：先给这一镜补一版契约再冻结计划。
    contract = client.post(
        f"/api/v1/shots/{shot['id']}/contracts",
        headers=admin["headers"],
        json={"payload": {"duration_seconds": 5, "camera": "static"}},
    )
    assert contract.status_code == 201, contract.text
    if freeze:
        locked = client.post(
            f"/api/v1/storyboards/{board['id']}/freeze", headers=admin["headers"]
        )
        assert locked.status_code == 200, locked.text
    return {**board, "shot": shot}


def _defaults(client, admin, project_id: str, defaults: dict):
    return client.put(
        f"/api/v1/projects/{project_id}/generation-defaults",
        headers=admin["headers"],
        json=defaults,
    )


def _overrides(client, admin, shot_id: str, overrides: dict):
    return client.put(
        f"/api/v1/shots/{shot_id}/generation-overrides",
        headers=admin["headers"],
        json=overrides,
    )


def _check(client, admin, shot_id: str, parameters: dict | None = None):
    return client.post(
        f"/api/v1/shots/{shot_id}/generation-check",
        headers=admin["headers"],
        json={
            "capability": "video_generation",
            "prompt": "雨夜，冷色调，推镜",
            "parameters": parameters or {},
        },
    )


def _task(client, admin, project_id: str, shot_id: str, parameters: dict):
    return client.post(
        f"/api/v1/projects/{project_id}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={
            "capability": "video_generation",
            "prompt": "雨夜，冷色调，推镜",
            "parameters": parameters,
            "shot_id": shot_id,
        },
    )


def test_parameters_follow_project_then_shot_then_request(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _storyboard(client, admin, episode["id"], freeze=True)
    shot_id = board["shot"]["id"]

    defaults = _defaults(client, admin, project["record_id"], {"ratio": "9:16", "fps": 25})
    assert defaults.status_code == 200
    overrides = _overrides(client, admin, shot_id, {"fps": 30, "motion": "slow"})
    assert overrides.status_code == 200

    report = _check(client, admin, shot_id, {"ratio": "16:9"}).json()["data"]
    assert report["ok"] is True
    assert report["parameters"] == {"ratio": "16:9", "fps": 30, "motion": "slow"}
    # 请求覆盖 > 镜级覆盖 > 项目默认，来源逐键可解释。
    assert report["parameter_sources"] == {
        "ratio": "request",
        "fps": "shot_override",
        "motion": "shot_override",
    }

    task = _task(client, admin, project["record_id"], shot_id, {"ratio": "16:9"})
    assert task.status_code == 201, task.text
    row = db_session.get(
        GenerationTask, uuid.UUID(task.json()["data"]["id"])
    )
    assert row.request_payload["parameters"] == {"ratio": "16:9", "fps": 30, "motion": "slow"}
    assert row.request_payload["parameter_sources"]["fps"] == "shot_override"


def test_gate_reports_every_failure_at_once(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _storyboard(client, admin, episode["id"], freeze=False)
    shot_id = board["shot"]["id"]
    # 预算用尽：写一条与预算等额的用量，让预算门禁与「计划未固化」同时失败。
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.budget = Decimal("100")
    db_session.add(
        UsageRecord(
            project_id=row.id,
            provider_code="seedance",
            model_code="seedance-1.0",
            capability="video",
            quantity=1,
            amount=Decimal("100"),
            estimated_amount=Decimal("100"),
        )
    )
    db_session.commit()

    report = _check(client, admin, shot_id).json()["data"]
    failed = {item["code"] for item in report["checks"] if not item["ok"]}
    assert "CONTRACT_FROZEN" in failed
    assert "BUDGET_AVAILABLE" in failed
    assert report["ok"] is False
    assert all(item["message"] for item in report["checks"] if not item["ok"])

    task = _task(client, admin, project["record_id"], shot_id, {})
    assert task.status_code == 409
    detail = task.json()["error"]
    # 计划未固化沿用既有业务码，但细节里仍带全部失败项。
    assert detail["code"] in ("plan_not_frozen", "GENERATION_GATE_FAILED")
    assert len(detail["details"]["checks"]) >= 2


def test_same_shot_active_task_blocks_resubmit(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _storyboard(client, admin, episode["id"], freeze=True)
    shot_id = board["shot"]["id"]

    first = _task(client, admin, project["record_id"], shot_id, {})
    assert first.status_code == 201, first.text
    # 排队中的同镜任务不算冲突（选片就要多候选），真正占用供应商的执行中才算。
    assert _check(client, admin, shot_id).json()["data"]["ok"] is True
    row = db_session.get(GenerationTask, uuid.UUID(first.json()["data"]["id"]))
    row.status = "running"
    db_session.commit()

    report = _check(client, admin, shot_id).json()["data"]
    conflict = [item for item in report["checks"] if item["code"] == "NO_CONFLICT"][0]
    assert conflict["ok"] is False
    assert conflict["detail"] == first.json()["data"]["id"]

    second = _task(client, admin, project["record_id"], shot_id, {})
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "GENERATION_GATE_FAILED"


def test_defaults_and_overrides_reject_non_object_payload(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _storyboard(client, admin, episode["id"], freeze=True)
    bad = client.put(
        f"/api/v1/projects/{project['record_id']}/generation-defaults",
        headers=admin["headers"],
        json=["ratio"],
    )
    assert bad.status_code == 422
    bad_shot = client.put(
        f"/api/v1/shots/{board['shot']['id']}/generation-overrides",
        headers=admin["headers"],
        json="fps",
    )
    assert bad_shot.status_code == 422
