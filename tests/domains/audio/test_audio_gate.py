"""S6·AUD-13 验收：音频字幕阶段门禁一次校验对白齐备、授权有效与字幕挂轨。"""

import uuid

from app.domains.audio import repository as audio_repo
from app.domains.audio.models import AudioAsset


def _project(client, admin, db_session=None, *, post: bool = False) -> dict:
    code = f"aud13-{uuid.uuid4().hex[:6]}"
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": "音频门禁验收", "episodes": 1},
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    project["code"] = code
    if post:
        from app.domains.projects.models import Project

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


def _save_script(client, admin, episode_id: str, lines: list[tuple[str, str]]):
    blocks = [
        {
            "block_type": "动作",
            "speaker": "",
            "content": "雨夜，邮局挂钟停在三点整。",
            "scene_number": 1,
        }
    ]
    blocks += [
        {"block_type": "对白", "speaker": speaker, "content": text, "scene_number": 1}
        for speaker, text in lines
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


def _one_line(client, admin, episode_id: str) -> None:
    response = _save_script(client, admin, episode_id, [("林夏", "这封信不是我写的。")])
    assert response.status_code in (200, 201), response.text


def _subtitle(client, admin, episode_id: str) -> dict:
    created = client.post(
        f"/api/v1/episodes/{episode_id}/subtitle-tracks", headers=admin["headers"], json={}
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]["track"]


def _voice(client, admin, project_code: str, character: str, expires: str = "2027-06-30"):
    return client.post(
        "/api/v1/voice-profiles",
        headers=admin["headers"],
        json={
            "project": project_code,
            "character_name": character,
            "language": "普通话",
            "timbre": "低沉克制",
            "rate": "中速",
            "emotion_range": "克制到爆发",
            "coverage": "全剧",
            "rights_note": "商用授权书已留档",
            "rights_expires_on": expires,
        },
    )


def _timeline(client, admin, project_id: str, entries: int):
    subtitle_items = [
        {"text": f"第 {index} 句", "start": (index - 1) * 3000, "end": index * 3000}
        for index in range(1, entries + 1)
    ]
    return client.post(
        f"/api/v1/projects/{project_id}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "timebase": 25,
            "duration_ms": 60000,
            "tracks": [
                {"name": "V1", "kind": "video", "items": [{"label": "E1-S01", "w": 30}]},
                {"name": "S1", "kind": "subtitle", "items": subtitle_items},
            ],
        },
    )


def _gate(client, admin, project_id: str, episode: int | None = None) -> dict:
    query = f"?episode={episode}" if episode else ""
    response = client.get(
        f"/api/v1/projects/{project_id}/audio-gate{query}", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _by_code(gate: dict, code: str) -> list[dict]:
    return [row for row in gate["items"] if row["code"] == code]


def test_gate_names_missing_dialogue_and_subtitle_per_episode(client, admin) -> None:
    project = _project(client, admin)
    _episode(client, admin, project["record_id"])

    gate = _gate(client, admin, project["record_id"])
    assert [row["group"] for row in gate["by_group"]] == ["对白齐备", "授权有效", "字幕挂轨"]
    missing = _by_code(gate, "DIALOGUE_REQUIRED")[0]
    assert missing["episode"] == 1
    assert missing["ok"] is False
    assert missing["object"] == "第 1 集台词"
    subtitle = _by_code(gate, "SUBTITLE_REQUIRED")[0]
    assert subtitle["object"] == "第 1 集字幕"
    assert gate["summary"]["blocking"] is True
    assert gate["summary"]["failed"] == gate["summary"]["items"]


def test_gate_lists_every_unvoiced_line_and_missing_voice_profile(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(
        client,
        admin,
        episode["id"],
        [("林夏", "这封信不是我写的。"), ("周屿", "可它写的是你的名字。")],
    ).status_code in (200, 201)

    gate = _gate(client, admin, project["record_id"], episode=1)
    unvoiced = _by_code(gate, "DIALOGUE_UNVOICED")
    assert [row["object"] for row in unvoiced] == ["E01-B02 · 林夏", "E01-B03 · 周屿"]
    profiles = _by_code(gate, "VOICE_PROFILE_MISSING")
    assert [row["object"] for row in profiles] == ["周屿 · 音色档案", "林夏 · 音色档案"]
    assert all(row["episode"] == 1 for row in unvoiced + profiles)


def test_gate_reports_expired_voice_rights(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _one_line(client, admin, episode["id"])
    created = _voice(client, admin, project["code"], "林夏")
    assert created.status_code == 201, created.text
    profile = created.json()["data"]
    import datetime as dt

    from app.domains.audio.models import VoiceProfile

    row = db_session.get(VoiceProfile, uuid.UUID(profile["id"]))
    row.rights_expires_on = dt.date(2026, 1, 31)
    db_session.commit()

    gate = _gate(client, admin, project["record_id"], episode=1)
    rights = _by_code(gate, "VOICE_RIGHTS")[0]
    assert rights["ok"] is False
    assert rights["episode"] == 1
    assert "2026-01-31 到期" in rights["detail"]


def test_gate_requires_subtitle_on_frozen_timeline(client, admin, db_session) -> None:
    project = _project(client, admin, db_session, post=True)
    project_id = project["record_id"]
    episode = _episode(client, admin, project_id)
    _one_line(client, admin, episode["id"])
    _subtitle(client, admin, episode["id"])

    without_timeline = _gate(client, admin, project_id, episode=1)
    missing = _by_code(without_timeline, "SUBTITLE_TIMELINE_MISSING")[0]
    assert missing["object"] == "第 1 集时间线"

    assert _timeline(client, admin, project_id, 0).status_code == 201
    empty_track = _gate(client, admin, project_id, episode=1)
    not_on_track = _by_code(empty_track, "SUBTITLE_NOT_ON_TRACK")[0]
    assert not_on_track["ok"] is False
    assert "字幕轨条目" in not_on_track["detail"]


def test_gate_passes_when_dialogue_rights_and_subtitle_all_ready(
    client, admin, db_session
) -> None:
    project = _project(client, admin, db_session, post=True)
    project_id = project["record_id"]
    episode = _episode(client, admin, project_id)
    _one_line(client, admin, episode["id"])
    assert _voice(client, admin, project["code"], "林夏").status_code == 201
    track = _subtitle(client, admin, episode["id"])

    asset = AudioAsset(
        project_id=uuid.UUID(project_id),
        code=audio_repo.next_audio_code(db_session),
        kind="对白",
        name="第一集第一句",
        source="平台合成",
        rights_note="平台内部合成，不涉及第三方授权",
        status="已通过",
        storage_key="audio/test/e01-b02.wav",
        used_in="E01-B02",
        duration_ms=3200,
        sample_rate=48000,
        origin="合成",
    )
    db_session.add(asset)
    db_session.commit()

    assert _timeline(client, admin, project_id, track["line_count"]).status_code == 201
    gate = _gate(client, admin, project_id, episode=1)
    assert gate["summary"]["blocking"] is False
    assert gate["summary"]["failed"] == 0
    assert _by_code(gate, "DIALOGUE_VOICED")[0]["object"] == "E01-B02 · 林夏"
    assert _by_code(gate, "SUBTITLE_ON_TRACK")[0]["ok"] is True
