"""S2·AUD-06：时间线音频轨取源——对白、音乐、音效轨道能否取到真实音频。

页面与渲染共用同一判定：条目状态、授权依据、文件落盘三关都过才算「已就绪」，
声明了引用却取不到的片段让整条轨道标记不可用，未绑定的占位片段同样不算可用。
"""

import io
import uuid
import wave
from datetime import date, timedelta

from app.domains.projects.models import Project


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"at-{uuid.uuid4().hex[:6]}", "name": "音频取源验收", "budget": 100},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _post_state(db_session, record_id: str) -> Project:
    project = db_session.get(Project, uuid.UUID(record_id))
    project.status = "后期制作中"
    db_session.commit()
    return project


def _future(days: int = 30) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _wav(seconds: float = 0.5, rate: int = 8000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


def _upload(client, admin, project, filename: str = "theme.wav") -> dict:
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": (filename, _wav(), "audio/wav")},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _audio(client, admin, project, **overrides) -> dict:
    body = {
        "project": project["id"],
        "kind": "配乐",
        "name": "主题曲",
        "source": "作曲库 SC-2026",
        "rights_note": "授权书 AU-2026-021，含短剧分发",
        "rights_expires_on": _future(),
    }
    body.update(overrides)
    response = client.post("/api/v1/audio-assets", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _attach(client, admin, code: str, media_code: str) -> None:
    response = client.post(
        f"/api/v1/audio-assets/{code}/file",
        headers=admin["headers"],
        json={"media": media_code},
    )
    assert response.status_code == 200, response.text


def _approve(client, admin, code: str) -> None:
    response = client.patch(
        f"/api/v1/audio-assets/{code}",
        headers=admin["headers"],
        json={"status": "已通过"},
    )
    assert response.status_code == 200, response.text


def _ready_audio(client, admin, project, **overrides) -> dict:
    media = _upload(client, admin, project)
    row = _audio(client, admin, project, **overrides)
    _attach(client, admin, row["code"], media["code"])
    _approve(client, admin, row["code"])
    row["storage_key"] = media["storage_key"]
    row["asset_code"] = media["code"]
    return row


def _timeline(client, admin, project, tracks: list[dict], seconds: int = 2) -> dict:
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "tracks": tracks,
            "timebase": 25,
            "duration_ms": seconds * 1000,
            "note": "音频取源验收",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _report(client, admin, timeline: dict) -> dict:
    response = client.get(
        f"/api/v1/timelines/{timeline['record_id']}/audio-tracks", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_bound_audio_with_file_and_rights_makes_track_available(client, admin, db_session) -> None:
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    row = _ready_audio(client, admin, project)
    timeline = _timeline(
        client,
        admin,
        project,
        [
            {
                "kind": "music",
                "name": "音乐轨",
                "items": [
                    {"id": "M1", "label": "主题曲", "audio": row["code"], "start": 0, "end": 1800}
                ],
            }
        ],
    )

    report = _report(client, admin, timeline)
    track = report["tracks"][0]
    assert track["kind"] == "music"
    assert track["available"] is True
    assert track["state"] == "可用"
    assert track["readyCount"] == 1
    assert track["gain"] == 0.3
    item = track["items"][0]
    assert item["state"] == "已就绪"
    assert item["code"] == row["code"]
    assert item["duration"] == 1800
    assert report["summary"] == {
        "tracks": 1,
        "availableTracks": 1,
        "items": 1,
        "ready": 1,
        "blocked": 0,
        "unbound": 0,
    }


def test_audio_item_without_file_marks_track_unavailable(client, admin, db_session) -> None:
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    row = _audio(client, admin, project)
    _approve(client, admin, row["code"])
    timeline = _timeline(
        client,
        admin,
        project,
        [
            {
                "kind": "sfx",
                "name": "音效轨",
                "items": [
                    {"id": "F1", "label": "脚步", "audio": row["code"], "start": 0, "end": 900}
                ],
            }
        ],
    )

    report = _report(client, admin, timeline)
    track = report["tracks"][0]
    assert track["available"] is False
    assert track["state"] == "不可用"
    assert "缺源" in track["reason"]
    assert track["items"][0]["state"] == "缺源"
    assert report["summary"]["blocked"] == 1


def test_placeholder_item_without_reference_is_not_available(client, admin, db_session) -> None:
    """前端新建时间线会给每条轨铺一段占位片段，占位不等于可取到音频。"""
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    timeline = _timeline(
        client,
        admin,
        project,
        [
            {
                "kind": "dialogue",
                "name": "对白轨",
                "items": [{"id": "A1", "label": "对白混音", "start": 0, "end": 2000}],
            }
        ],
    )

    report = _report(client, admin, timeline)
    track = report["tracks"][0]
    assert track["available"] is False
    assert "未绑定" in track["reason"]
    assert track["items"][0]["state"] == "未绑定"
    assert report["summary"]["unbound"] == 1


def test_disabled_entry_blocks_the_track(client, admin, db_session) -> None:
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    row = _ready_audio(client, admin, project)
    disabled = client.patch(
        f"/api/v1/audio-assets/{row['code']}",
        headers=admin["headers"],
        json={"status": "已停用"},
    )
    assert disabled.status_code == 200, disabled.text
    timeline = _timeline(
        client,
        admin,
        project,
        [
            {
                "kind": "music",
                "name": "音乐轨",
                "items": [{"id": "M1", "audio": row["code"], "start": 0, "end": 1000}],
            }
        ],
    )

    report = _report(client, admin, timeline)
    assert report["tracks"][0]["available"] is False
    assert report["tracks"][0]["items"][0]["state"] == "已停用"


def test_item_can_reference_the_media_asset_code(client, admin, db_session) -> None:
    """片段写素材编号时按素材反查台账条目，避免两套编号各认一半。"""
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    row = _ready_audio(client, admin, project)
    timeline = _timeline(
        client,
        admin,
        project,
        [
            {
                "kind": "dialogue",
                "name": "对白轨",
                "items": [
                    {"id": "D1", "asset": row["asset_code"], "start": 0, "end": 1200}
                ],
            }
        ],
    )

    report = _report(client, admin, timeline)
    track = report["tracks"][0]
    assert track["available"] is True, track["items"][0]["reason"]
    assert report["tracks"][0]["items"][0]["code"] == row["code"]


def test_timeline_without_audio_tracks_reports_nothing(client, admin, db_session) -> None:
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    timeline = _timeline(
        client,
        admin,
        project,
        [{"kind": "video", "name": "视频轨", "items": [{"id": "V1", "start": 0, "end": 1000}]}],
    )

    report = _report(client, admin, timeline)
    assert report["tracks"] == []
    assert report["summary"]["tracks"] == 0
    assert report["summary"]["items"] == 0
