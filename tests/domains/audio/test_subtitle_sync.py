"""S6·AUD-14 验收：配音完成后自动生成或更新字幕草稿并标记待校对。"""

import uuid

from app.domains.audio import service as audio_service


def _project(client, admin) -> dict:
    code = f"aud14-{uuid.uuid4().hex[:6]}"
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": "配音字幕联动验收", "episodes": 1},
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


def _sync(db, project_id: str):
    return audio_service.sync_subtitle_draft(
        db, project_id=uuid.UUID(project_id), episode_number=1
    )


def _stage(client, admin, project_id: str) -> dict:
    response = client.get(
        f"/api/v1/projects/{project_id}/episodes/1/voice-stage",
        headers=admin["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_sync_creates_pending_subtitle_draft(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )

    draft, action = _sync(db_session, project["record_id"])
    db_session.commit()
    assert action == "created"
    assert draft is not None
    assert draft.status == "待校对"
    assert "配音完成后自动生成" in draft.timeline_note
    subtitle = _stage(client, admin, project["record_id"])["subtitle"]
    assert subtitle["version"] == "v1"
    assert subtitle["status"] == "待校对"


def test_sync_refreshes_stale_draft_after_script_change(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )
    first, _ = _sync(db_session, project["record_id"])
    db_session.commit()
    assert first is not None

    assert _save_script(
        client, admin, episode["id"], ["这封信不是我写的。", "柜台下面还有一封。"]
    ).status_code in (200, 201)

    fresh, action = _sync(db_session, project["record_id"])
    db_session.commit()
    assert action == "refreshed"
    assert fresh is not None
    assert fresh.version == "v2"
    assert fresh.line_count == 2
    assert fresh.status == "待校对"
    assert "自动更新" in fresh.timeline_note


def test_sync_keeps_current_draft_without_new_version(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], ["这封信不是我写的。"]).status_code in (
        200,
        201,
    )
    first, _ = _sync(db_session, project["record_id"])
    db_session.commit()

    again, action = _sync(db_session, project["record_id"])
    db_session.commit()
    assert action == "current"
    assert again is not None and first is not None
    assert again.id == first.id
    assert _stage(client, admin, project["record_id"])["subtitle"]["version"] == "v1"


def test_sync_reports_missing_episode(client, admin, db_session) -> None:
    project = _project(client, admin)
    track, action = _sync(db_session, project["record_id"])
    assert action == "missing"
    assert track is None
