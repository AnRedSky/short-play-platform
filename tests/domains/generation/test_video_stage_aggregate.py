"""S4·VID-13：视频阶段聚合读取。

页面渲染视频阶段只需要一次请求：分镜版本、逐镜候选、最近任务与失败原因。
失败原因取后端原始错误，换镜重试前就能看到「为什么失败」。
"""

import uuid

from app.domains.creation.models import Episode, Shot, Storyboard
from app.domains.generation.models import GenerationTask
from app.utils.datetime import utcnow


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"vs-{uuid.uuid4().hex[:6]}", "name": "视频阶段聚合"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _storyboard_with_shots(db_session, project_id: str, count: int = 2) -> list[Shot]:
    episode = Episode(project_id=uuid.UUID(project_id), episode_number=1, title="第一集")
    db_session.add(episode)
    db_session.flush()
    storyboard = Storyboard(
        episode_id=episode.id, version_number=1, status="已固化", locked_at=utcnow()
    )
    db_session.add(storyboard)
    db_session.flush()
    shots = [
        Shot(
            storyboard_id=storyboard.id,
            shot_number=index,
            description=f"第 {index} 镜",
            prompt=f"prompt-{index}",
            duration_seconds=3,
            status="draft",
        )
        for index in range(1, count + 1)
    ]
    db_session.add_all(shots)
    db_session.commit()
    return shots


def _failed_task(db_session, project_id: str, shot_id, message: str) -> GenerationTask:
    task = GenerationTask(
        project_id=uuid.UUID(project_id),
        capability="video_generation",
        provider_code="mock",
        model_code="mock-video-1",
        status="failed",
        idempotency_key=uuid.uuid4().hex,
        request_payload={"shot_id": str(shot_id), "prompt": "开场推镜"},
        result_payload={},
        error_code="PROVIDER_UNAVAILABLE",
        error_message=message,
        max_attempts=3,
        attempt_count=1,
    )
    db_session.add(task)
    db_session.commit()
    return task


def _stage(client, admin, project_id: str, episode: int = 1):
    return client.get(
        f"/api/v1/projects/{project_id}/episodes/{episode}/video-stage",
        headers=admin["headers"],
    )


def test_video_stage_returns_shots_and_summary_in_one_request(client, admin, db_session) -> None:
    project = _project(client, admin)
    shots = _storyboard_with_shots(db_session, project["record_id"])

    response = _stage(client, admin, project["record_id"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["episode_number"] == 1
    assert data["storyboard"]["version"] == "v1"
    assert data["storyboard"]["locked"] is True
    assert [row["shot_number"] for row in data["shots"]] == [1, 2]
    assert data["shots"][0]["shot_id"] == str(shots[0].id)
    assert data["shots"][0]["prompt"] == "prompt-1"
    assert data["shots"][0]["candidates"] == []
    assert data["shots"][0]["latest_task"] is None
    assert data["summary"] == {"shots": 2, "with_candidates": 0, "selected": 0, "failed": 0}
    assert data["blockers"] == []


def test_failed_shot_reports_backend_reason_as_blocker(client, admin, db_session) -> None:
    project = _project(client, admin)
    shots = _storyboard_with_shots(db_session, project["record_id"])
    _failed_task(
        db_session,
        project["record_id"],
        shots[1].id,
        "供应商返回超时，请稍后重试或改用其他模型",
    )

    data = _stage(client, admin, project["record_id"]).json()["data"]
    assert data["shots"][1]["latest_task"]["status"] == "failed"
    assert data["shots"][1]["latest_task"]["error_code"] == "PROVIDER_UNAVAILABLE"
    assert data["summary"]["failed"] == 1
    assert data["blockers"] == [
        {
            "shot_number": 2,
            "code": "PROVIDER_UNAVAILABLE",
            "message": "供应商返回超时，请稍后重试或改用其他模型",
        }
    ]


def test_episode_without_storyboard_returns_empty_stage(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = Episode(project_id=uuid.UUID(project["record_id"]), episode_number=1, title="空集")
    db_session.add(episode)
    db_session.commit()

    data = _stage(client, admin, project["record_id"]).json()["data"]
    assert data["storyboard"] is None
    assert data["shots"] == []
    assert data["summary"]["shots"] == 0


def test_missing_episode_is_reported_not_silently_empty(client, admin) -> None:
    project = _project(client, admin)
    response = _stage(client, admin, project["record_id"], episode=9)
    assert response.status_code == 404
