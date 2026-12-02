"""S6·AUD-12 验收：口型校验按集提交、结论留档、未通过阻断该集成片。"""

import subprocess
import uuid

from app.domains.projects.models import Project
from app.infrastructure.media import MediaBinaries


def _project(client, admin, db_session, *, episodes: int = 1, post: bool = False) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"aud12-{uuid.uuid4().hex[:6]}",
            "title": "口型校验验收",
            "episodes": episodes,
        },
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    if post:
        row = db_session.get(Project, uuid.UUID(project["record_id"]))
        row.status = "后期制作中"
        db_session.commit()
    return project


def _episode(client, admin, project_id: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集", "synopsis": ""},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _save_script(client, admin, episode_id: str, lines: list[str]):
    blocks = [
        {
            "block_type": "动作",
            "speaker": "",
            "content": "雨夜，邮局挂钟停在三点整。",
            "scene_number": 1,
        }
    ]
    blocks += [
        {"block_type": "对白", "speaker": "林夏", "content": text, "scene_number": 1}
        for text in lines
    ]
    return client.post(
        f"/api/v1/episodes/{episode_id}/script-blocks",
        headers=admin["headers"],
        json={
            "scenes": [
                {"scene_number": 1, "location": "旧城邮局", "time_of_day": "夜", "summary": ""}
            ],
            "blocks": blocks,
        },
    )


def _subtitle(client, admin, episode_id: str) -> dict:
    created = client.post(
        f"/api/v1/episodes/{episode_id}/subtitle-tracks", headers=admin["headers"], json={}
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]["track"]


def _submit(client, admin, project_id: str, episode: int, note: str = ""):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/{episode}/lip-sync-checks",
        headers=admin["headers"],
        json={"note": note},
    )


def _conclude(client, admin, check_id: str, **payload):
    body = {"passed": True, "offset_ms": 0, "failed_shots": [], "detail": ""}
    body.update(payload)
    return client.post(
        f"/api/v1/lip-sync-checks/{check_id}/conclusion", headers=admin["headers"], json=body
    )


def _list(client, admin, project_id: str, episode: int = 1) -> dict:
    response = client.get(
        f"/api/v1/projects/{project_id}/episodes/{episode}/lip-sync-checks",
        headers=admin["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_submit_requires_subtitle_track(client, admin) -> None:
    project = _project(client, admin, None)
    _episode(client, admin, project["record_id"])

    response = _submit(client, admin, project["record_id"], 1)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "LIP_SYNC_SUBTITLE_REQUIRED"


def test_submit_refuses_stale_subtitle(client, admin) -> None:
    project = _project(client, admin, None)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )
    _subtitle(client, admin, episode["id"])
    assert _save_script(client, admin, episode["id"], ["柜台下面还有一封。"]).status_code in (
        200,
        201,
    )

    response = _submit(client, admin, project["record_id"], 1)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "LIP_SYNC_SUBTITLE_STALE"


def test_submit_locks_subtitle_version_and_rejects_duplicate(client, admin) -> None:
    project = _project(client, admin, None)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )
    track = _subtitle(client, admin, episode["id"])

    created = _submit(client, admin, project["record_id"], 1, note="连夜跑了一遍")
    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["submission_no"] == 1
    assert data["code"] == "LS-01-01"
    assert data["status"] == "待校验"
    assert data["subtitle_track_id"] == track["id"]
    assert data["subtitle_version"] == track["version"]
    assert data["passed"] is False and data["failed"] is False

    again = _submit(client, admin, project["record_id"], 1)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "LIP_SYNC_ALREADY_RUNNING"

    listing = _list(client, admin, project["record_id"])
    assert len(listing["data"]) == 1
    assert listing["meta"]["latest"]["code"] == "LS-01-01"
    assert listing["meta"]["blocking"] == ""


def test_conclusion_requires_shots_and_cannot_repeat(client, admin) -> None:
    project = _project(client, admin, None)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )
    _subtitle(client, admin, episode["id"])
    check_id = _submit(client, admin, project["record_id"], 1).json()["data"]["id"]

    missing = _conclude(client, admin, check_id, passed=False, offset_ms=120)
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "LIP_SYNC_FAILED"

    failed = _conclude(
        client,
        admin,
        check_id,
        passed=False,
        offset_ms=120,
        failed_shots=["E01-S03", "E01-S07"],
        detail="两处口型对不上",
    )
    assert failed.status_code == 200, failed.text
    data = failed.json()["data"]
    assert data["status"] == "未通过"
    assert data["failed"] is True
    assert data["failed_shots"] == ["E01-S03", "E01-S07"]
    assert data["offset_ms"] == 120
    assert data["concluded_at"]

    repeat = _conclude(client, admin, check_id)
    assert repeat.status_code == 409
    assert repeat.json()["error"]["code"] == "LIP_SYNC_ALREADY_CONCLUDED"

    listing = _list(client, admin, project["record_id"])
    assert listing["meta"]["latest"]["status"] == "未通过"
    assert "E01-S03" in listing["meta"]["blocking"]


def test_subtitle_listing_carries_latest_lip_sync_conclusion(client, admin) -> None:
    project = _project(client, admin, None)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )
    _subtitle(client, admin, episode["id"])
    before = client.get("/api/v1/subtitles", headers=admin["headers"]).json()["data"]
    assert before[0]["lip_sync"] is None

    check_id = _submit(client, admin, project["record_id"], 1).json()["data"]["id"]
    assert _conclude(
        client, admin, check_id, passed=False, offset_ms=60, failed_shots=["E01-S04"]
    ).status_code == 200

    after = client.get("/api/v1/subtitles", headers=admin["headers"]).json()["data"]
    latest = after[0]["lip_sync"]
    assert latest["code"] == "LS-01-01"
    assert latest["status"] == "未通过"
    assert latest["failed_shots"] == ["E01-S04"]


def _video(tmp_path, name: str) -> bytes:
    target = tmp_path / name
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            MediaBinaries().require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=orange:s=160x90",
            "-t",
            "1",
            "-r",
            "25",
            "-pix_fmt",
            "yuv420p",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target.read_bytes()


def _frozen_timeline(client, admin, project_id: str) -> str:
    created = client.post(
        f"/api/v1/projects/{project_id}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "timebase": 25,
            "duration_ms": 90000,
            "tracks": [{"name": "V1", "items": [{"label": "E1-S01", "w": 30}]}],
        },
    )
    assert created.status_code == 201, created.text
    timeline_id = created.json()["data"]["record_id"]
    frozen = client.post(f"/api/v1/timelines/{timeline_id}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text
    return timeline_id


def _asset(client, admin, project_id: str, tmp_path, name: str) -> str:
    upload = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": (name, _video(tmp_path, name), "video/mp4")},
        data={"title": name, "episode_number": "1"},
    )
    assert upload.status_code == 201, upload.text
    return upload.json()["data"]["id"]


def _output(client, admin, project_id: str, timeline_id: str, asset_id: str):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/1/outputs",
        headers=admin["headers"],
        json={"timeline_version_id": timeline_id, "asset_id": asset_id},
    )


def test_failed_conclusion_blocks_output_until_passed(
    client, admin, db_session, tmp_path
) -> None:
    project = _project(client, admin, db_session, post=True)
    project_id = project["record_id"]
    episode = _episode(client, admin, project_id)
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )
    _subtitle(client, admin, episode["id"])
    timeline_id = _frozen_timeline(client, admin, project_id)
    asset_id = _asset(client, admin, project_id, tmp_path, "EP01.mp4")

    check_id = _submit(client, admin, project_id, 1).json()["data"]["id"]
    assert _conclude(
        client,
        admin,
        check_id,
        passed=False,
        offset_ms=90,
        failed_shots=["E01-S02"],
    ).status_code == 200

    blocked = _output(client, admin, project_id, timeline_id, asset_id)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "LIP_SYNC_FAILED"
    assert "E01-S02" in blocked.json()["error"]["message"]

    resubmit = _submit(client, admin, project_id, 1, note="补录后重跑")
    assert resubmit.status_code == 201, resubmit.text
    second = resubmit.json()["data"]
    assert second["submission_no"] == 2
    assert _conclude(client, admin, second["id"]).status_code == 200

    allowed = _output(client, admin, project_id, timeline_id, asset_id)
    assert allowed.status_code == 201, allowed.text
    assert _list(client, admin, project_id)["meta"]["blocking"] == ""
