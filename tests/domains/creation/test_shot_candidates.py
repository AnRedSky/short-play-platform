"""镜头候选链路：派发 → 尝试 → 产物落盘 → 候选选中。

一律用真实字节（内联 base64 的极小 mp4）走 ``_materialize_output``，
由文件是否真的落盘决定候选是否可选，mock 的空头产物不会被选中。
"""

import base64
import uuid

from app.domains.creation.models import Episode, Shot, Storyboard
from app.domains.generation import service as generation_service
from app.domains.generation.models import GenerationTask
from app.utils.datetime import utcnow

# 13 字节的 mp4 头部：足以证明「字节被解码后按 video/mp4 落盘」。
TINY_MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00"


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"cand-{uuid.uuid4().hex[:6]}", "name": "候选链路"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _shot(db_session, record_id: str) -> Shot:
    episode = Episode(
        project_id=uuid.UUID(record_id), episode_number=1, title="第一集"
    )
    db_session.add(episode)
    db_session.flush()
    storyboard = Storyboard(
        episode_id=episode.id, version_number=1, status="已固化", locked_at=utcnow()
    )
    db_session.add(storyboard)
    db_session.flush()
    shot = Shot(storyboard_id=storyboard.id, shot_number=1, description="开场推镜")
    db_session.add(shot)
    db_session.commit()
    return shot


def _queue_task(client, admin, project_id: str, shot_id) -> dict:
    response = client.post(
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
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _dispatch_all(client, admin) -> None:
    response = client.post(
        "/api/v1/generation/queue/dispatch?limit=20", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text


def _materialize(db_session, task_id) -> str:
    task = db_session.get(GenerationTask, uuid.UUID(str(task_id)))
    task.result_payload = generation_service._materialize_output(
        task,
        {
            "content_base64": base64.b64encode(TINY_MP4).decode(),
            "mime_type": "video/mp4",
        },
    )
    db_session.commit()
    return task.result_payload["storage_key"]


def test_candidate_needs_real_bytes_then_selection_is_idempotent(client, admin, db_session):
    project = _project(client, admin)
    shot = _shot(db_session, project["record_id"])

    first = _queue_task(client, admin, project["record_id"], shot.id)
    second = _queue_task(client, admin, project["record_id"], shot.id)
    _dispatch_all(client, admin)

    listed = client.get(
        f"/api/v1/shots/{shot.id}/candidates", headers=admin["headers"]
    )
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    assert {row["task_id"] for row in rows} == {first["id"], second["id"]}
    # mock 只给空头 storage_key，文件不在，一律不可选。
    assert all(row["materialized"] is False for row in rows)
    assert all(row["selectable"] is False for row in rows)

    blocked = client.post(
        f"/api/v1/shots/{shot.id}/candidates/{first['id']}/select",
        headers=admin["headers"],
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["error"]["code"] == "CANDIDATE_NOT_MATERIALIZED"

    storage_key = _materialize(db_session, first["id"])
    assert storage_key.endswith(".mp4")

    listed = client.get(
        f"/api/v1/shots/{shot.id}/candidates?capability=video_generation",
        headers=admin["headers"],
    )
    ready = [row for row in listed.json()["data"] if row["task_id"] == first["id"]][0]
    assert ready["selectable"] is True
    assert ready["mime_type"] == "video/mp4"
    assert ready["size_bytes"] == len(TINY_MP4)
    assert ready["selected"] is False

    selected = client.post(
        f"/api/v1/shots/{shot.id}/candidates/{first['id']}/select",
        headers=admin["headers"],
    )
    assert selected.status_code == 200, selected.text
    assert selected.json()["data"]["selected"] is True

    replay = client.post(
        f"/api/v1/shots/{shot.id}/candidates/{first['id']}/select",
        headers=admin["headers"],
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["data"]["storage_key"] == storage_key

    db_session.expire_all()
    assert db_session.get(Shot, shot.id).selected_task_id == uuid.UUID(first["id"])
