"""S7·VID-12 验收：按集批量提交、并发上限与失败单项重提。

批量提交的价值在于「一集一次说完」：每镜一条结论、失败原因带业务码，
同一批重复点击不制造重复任务，失败项能单独重提而不是整集重来。
"""

import uuid

from sqlalchemy import select

from app.domains.generation.models import GenerationTask


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"batch-{uuid.uuid4().hex[:6]}", "title": "批量提交验收", "episodes": 1},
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


def _board(client, admin, episode_id: str, *, shots: int, freeze: bool) -> dict:
    created = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1, "note": "批量提交用分镜"},
    )
    assert created.status_code == 201, created.text
    board = created.json()["data"]
    shot_rows = []
    for index in range(1, shots + 1):
        shot_created = client.post(
            f"/api/v1/storyboards/{board['id']}/shots",
            headers=admin["headers"],
            json={
                "shot_number": index,
                "shot_size": "medium",
                "description": f"第 {index} 镜：雨夜邮局门口",
                "duration_seconds": 5,
                "prompt": "雨夜，冷色调，推镜",
            },
        )
        assert shot_created.status_code == 201, shot_created.text
        shot = shot_created.json()["data"]
        contract = client.post(
            f"/api/v1/shots/{shot['id']}/contracts",
            headers=admin["headers"],
            json={"payload": {"duration_seconds": 5, "camera": "static"}},
        )
        assert contract.status_code == 201, contract.text
        shot_rows.append(shot)
    if freeze:
        locked = client.post(
            f"/api/v1/storyboards/{board['id']}/freeze", headers=admin["headers"]
        )
        assert locked.status_code == 200, locked.text
    return {"id": board["id"], "shots": shot_rows}


def _batch(client, admin, project_id: str, body: dict):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/1/generation-batch",
        headers=admin["headers"],
        json=body,
    )


def test_batch_submits_all_shots_and_is_idempotent(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _board(client, admin, episode["id"], shots=2, freeze=True)

    first = _batch(
        client, admin, project["record_id"], {"capability": "video_generation", "prompt": ""}
    )
    assert first.status_code == 201, first.text
    data = first.json()["data"]
    assert data["requested"] == 2
    assert data["created"] == 2
    assert data["failed"] == 0
    assert data["storyboard"]["version"] == "v1"
    assert {item["status"] for item in data["items"]} == {"created"}
    assert "新提交 2" in data["summary"]

    # 同一批再点一次：在途任务先占位，不重复建任务。
    second = _batch(
        client, admin, project["record_id"], {"capability": "video_generation", "prompt": ""}
    )
    assert second.status_code == 201, second.text
    again = second.json()["data"]
    assert again["created"] == 0
    assert again["existing"] == 2

    rows = db_session.scalars(
        select(GenerationTask).where(GenerationTask.project_id == uuid.UUID(project["record_id"]))
    ).all()
    assert len(rows) == 2
    # 幂等键带集号、镜号与分镜版本，便于从任务反查是哪一批提交的。
    assert all("batch:1:" in row.idempotency_key for row in rows)
    assert {str(shot["id"]) for shot in board["shots"]} == {
        row.request_payload["shot_id"] for row in rows
    }


def test_batch_stops_at_the_concurrency_limit(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _board(client, admin, episode["id"], shots=2, freeze=True)

    result = _batch(
        client,
        admin,
        project["record_id"],
        {"capability": "video_generation", "max_concurrency": 1},
    )
    assert result.status_code == 201, result.text
    data = result.json()["data"]
    assert data["created"] == 1
    assert data["skipped"] == 1
    assert data["concurrency"] == {"limit": 1, "inflight": 0, "used": 1}
    skipped = [item for item in data["items"] if item["status"] == "skipped"]
    assert skipped[0]["code"] == "BATCH_CONCURRENCY_LIMIT"
    assert "并发上限" in skipped[0]["message"]


def test_batch_reports_per_shot_failures_without_failing_the_request(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    # 不固化：每一镜都会被门禁拦下，但批量请求本身仍应返回逐镜结论。
    _board(client, admin, episode["id"], shots=2, freeze=False)

    result = _batch(client, admin, project["record_id"], {"capability": "video_generation"})
    assert result.status_code == 201, result.text
    data = result.json()["data"]
    assert data["created"] == 0
    assert data["failed"] == 2
    assert len(data["failures"]) == 2
    assert all(item["code"] for item in data["failures"])
    assert all(item["message"] for item in data["failures"])


def test_failed_shot_can_be_retried_alone(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _board(client, admin, episode["id"], shots=2, freeze=True)
    shot_id = board["shots"][0]["id"]

    created = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={
            "capability": "video_generation",
            "prompt": "雨夜，冷色调，推镜",
            "parameters": {"episode_number": 1},
            "shot_id": shot_id,
        },
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["data"]["id"]

    # 模拟该镜最近一次执行失败：批量接口只在显式要求时按原任务重提。
    task = db_session.get(GenerationTask, uuid.UUID(task_id))
    task.status = "failed"
    task.attempt_count = 1
    task.error_code = "PROVIDER_UNAVAILABLE"
    task.error_message = "供应商不可达"
    db_session.commit()

    retried = _batch(
        client,
        admin,
        project["record_id"],
        {"capability": "video_generation", "shot_ids": [shot_id], "retry_failed": True},
    )
    assert retried.status_code == 201, retried.text
    data = retried.json()["data"]
    assert data["requested"] == 1
    assert data["retried"] == 1
    assert data["failed"] == 0
    assert data["items"][0]["task_id"] == task_id
    assert data["items"][0]["task_status"] in ("queued", "retry_wait")

    # 另一镜没有被带上，不会被顺手提交。
    others = db_session.scalars(
        select(GenerationTask).where(
            GenerationTask.project_id == uuid.UUID(project["record_id"]),
            GenerationTask.id != uuid.UUID(task_id),
        )
    ).all()
    assert others == []
