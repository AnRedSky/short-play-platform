"""选中候选后自动回填时间线：选完就能剪，不用再人工传一次成片。

只动草稿：该集没有时间线就自动建一版，已有草稿就更新该镜头的视频片段；
已冻结的时间线不动，项目还没进后期也不硬造时间线。
"""

import base64
import uuid

from sqlalchemy import select

from app.domains.creation.models import Episode, Shot, Storyboard
from app.domains.delivery import repository as delivery_repo
from app.domains.generation import service as generation_service
from app.domains.generation.models import GenerationTask
from app.domains.projects.models import Project
from app.utils.datetime import utcnow

TINY_MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00"


def _project(client, admin, *, status: str = "后期制作中") -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"fill-{uuid.uuid4().hex[:6]}", "name": "回填验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _post_state(db_session, record_id: str) -> None:
    project = db_session.get(Project, uuid.UUID(record_id))
    project.status = "后期制作中"
    db_session.commit()


def _episode(db_session, record_id: str) -> Episode:
    project_id = uuid.UUID(record_id)
    episode = db_session.scalars(
        select(Episode).where(
            Episode.project_id == project_id, Episode.episode_number == 1
        )
    ).first()
    if episode is not None:
        return episode
    episode = Episode(project_id=project_id, episode_number=1, title="第一集")
    db_session.add(episode)
    db_session.flush()
    return episode


def _shot(db_session, record_id: str, *, number: int = 1, seconds: int = 4) -> Shot:
    episode = _episode(db_session, record_id)
    storyboard = db_session.scalars(
        select(Storyboard).where(
            Storyboard.episode_id == episode.id, Storyboard.version_number == 1
        )
    ).first()
    if storyboard is None:
        storyboard = Storyboard(
            episode_id=episode.id, version_number=1, status="已固化", locked_at=utcnow()
        )
        db_session.add(storyboard)
        db_session.flush()
    shot = Shot(
        storyboard_id=storyboard.id,
        shot_number=number,
        description="开场推镜",
        duration_seconds=seconds,
    )
    db_session.add(shot)
    db_session.commit()
    return shot


def _ready_candidate(client, admin, db_session, project_id: str, shot_id) -> dict:
    created = client.post(
        f"/api/v1/projects/{project_id}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={
            "capability": "video_generation",
            "prompt": "开场推镜，雨夜",
            "provider_code": "mock",
            "model_code": "mock-video-1",
            "shot_id": str(shot_id),
        },
    )
    assert created.status_code == 201, created.text
    task = created.json()["data"]
    client.post("/api/v1/generation/queue/dispatch?limit=20", headers=admin["headers"])
    row = db_session.get(GenerationTask, uuid.UUID(task["id"]))
    row.result_payload = generation_service._materialize_output(
        row,
        {
            "content_base64": base64.b64encode(TINY_MP4).decode(),
            "mime_type": "video/mp4",
        },
    )
    db_session.commit()
    return task


def _select(client, admin, shot_id, task_id) -> dict:
    response = client.post(
        f"/api/v1/shots/{shot_id}/candidates/{task_id}/select",
        headers=admin["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_selecting_the_first_candidate_creates_a_draft_timeline(client, admin, db_session):
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    shot = _shot(db_session, project["record_id"], seconds=4)
    task = _ready_candidate(client, admin, db_session, project["record_id"], shot.id)

    data = _select(client, admin, shot.id, task["id"])
    timeline = data["timeline"]
    assert timeline["applied"] is True
    assert timeline["created"] is True
    assert timeline["asset"]

    created = delivery_repo.get_timeline_by_code(db_session, timeline["timeline"])
    assert created is not None
    video = [track for track in created.tracks if track.get("kind") == "video"][0]
    clip = video["items"][0]
    assert clip["shot"] == 1
    assert clip["asset"] == timeline["asset"]
    assert clip["start"] == 0
    assert clip["end"] == 4000
    assert created.clip_count == 1
    assert created.stale_clips == 0


def test_selecting_again_reuses_the_asset_and_keeps_one_clip(client, admin, db_session):
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    shot = _shot(db_session, project["record_id"])
    first = _ready_candidate(client, admin, db_session, project["record_id"], shot.id)
    _select(client, admin, shot.id, first["id"])

    replay = _select(client, admin, shot.id, first["id"])
    assert replay["timeline"]["applied"] is True
    assert replay["timeline"]["created"] is False

    timeline = delivery_repo.get_timeline_by_code(db_session, replay["timeline"]["timeline"])
    db_session.refresh(timeline)
    video = [track for track in timeline.tracks if track.get("kind") == "video"][0]
    assert len(video["items"]) == 1
    assert video["items"][0]["asset"] == replay["timeline"]["asset"]


def test_new_shot_clip_is_appended_in_shot_order(client, admin, db_session):
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    db_session.get(Project, uuid.UUID(project["record_id"]))
    first_shot = _shot(db_session, project["record_id"], number=1, seconds=3)
    second_shot = _shot(db_session, project["record_id"], number=2, seconds=5)
    first_task = _ready_candidate(client, admin, db_session, project["record_id"], first_shot.id)
    _select(client, admin, first_shot.id, first_task["id"])
    second_task = _ready_candidate(client, admin, db_session, project["record_id"], second_shot.id)
    data = _select(client, admin, second_shot.id, second_task["id"])

    timeline = delivery_repo.get_timeline_by_code(db_session, data["timeline"]["timeline"])
    db_session.refresh(timeline)
    video = [track for track in timeline.tracks if track.get("kind") == "video"][0]
    assert [item["shot"] for item in video["items"]] == [1, 2]
    assert video["items"][0]["start"] == 0
    assert video["items"][0]["end"] == 3000
    assert video["items"][1]["start"] == 3000
    assert video["items"][1]["end"] == 8000


def test_frozen_timeline_is_left_alone(client, admin, db_session):
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    shot = _shot(db_session, project["record_id"])
    first = _ready_candidate(client, admin, db_session, project["record_id"], shot.id)
    data = _select(client, admin, shot.id, first["id"])

    frozen = client.post(
        f"/api/v1/timelines/{data['timeline']['timeline']}/freeze", headers=admin["headers"]
    )
    assert frozen.status_code == 200, frozen.text

    second = _ready_candidate(client, admin, db_session, project["record_id"], shot.id)
    again = _select(client, admin, shot.id, second["id"])
    assert again["timeline"]["applied"] is False
    assert "冻结" in again["timeline"]["reason"]

    timeline = delivery_repo.get_timeline_by_code(db_session, data["timeline"]["timeline"])
    db_session.refresh(timeline)
    assert len(timeline.tracks[0]["items"]) == 1


def test_project_not_in_post_state_skips_the_backfill(client, admin, db_session):
    project = _project(client, admin)
    shot = _shot(db_session, project["record_id"])
    task = _ready_candidate(client, admin, db_session, project["record_id"], shot.id)

    data = _select(client, admin, shot.id, task["id"])
    assert data["timeline"]["applied"] is False
    assert "后期" in data["timeline"]["reason"]
    assert data["selected"] is True
