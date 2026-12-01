"""S2·AUD-03 / DAT-04：音频条目与真实文件绑定、缺失打标与待补清单。"""

import io
import uuid
import wave
from datetime import date, timedelta


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"af-{uuid.uuid4().hex[:6]}", "name": "Audio File Pilot", "budget": 100},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _future(days: int = 30) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _audio(client, admin, project, **overrides):
    body = {
        "project": project["id"],
        "kind": "配乐",
        "name": "主题曲",
        "source": "作曲库 SC-2026",
        "rights_note": "授权书 AU-2026-021，含短剧分发",
        "rights_expires_on": _future(),
    }
    body.update(overrides)
    return client.post("/api/v1/audio-assets", headers=admin["headers"], json=body)


def _wav(seconds: float = 0.2, rate: int = 8000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


def _upload(client, admin, project, data: bytes, filename: str, mime: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": (filename, data, mime)},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_audio_asset_without_file_is_marked_and_listed_as_pending(client, admin) -> None:
    project = _project(client, admin)
    created = _audio(client, admin, project)
    assert created.status_code == 201, created.text
    row = created.json()["data"]

    assert row["storage_key"] == ""
    assert row["origin"] == "存量待补"
    assert row["file_missing"] is True
    assert row["media_asset_id"] is None

    pending = client.get(
        f"/api/v1/audio-assets/pending-file?project={project['id']}", headers=admin["headers"]
    )
    assert pending.status_code == 200
    assert row["code"] in [item["code"] for item in pending.json()["data"]]


def test_audio_asset_binds_real_file_and_leaves_pending_list(client, admin) -> None:
    project = _project(client, admin)
    asset = _upload(client, admin, project, _wav(), "theme.wav", "audio/wav")
    row = _audio(client, admin, project).json()["data"]

    attached = client.post(
        f"/api/v1/audio-assets/{row['code']}/file",
        headers=admin["headers"],
        json={"media": asset["code"]},
    )
    assert attached.status_code == 200, attached.text
    data = attached.json()["data"]
    assert data["storage_key"] == asset["storage_key"]
    assert data["media_asset_id"] == asset["id"]
    assert data["origin"] == "上传"
    assert data["file_missing"] is False

    pending = client.get(
        f"/api/v1/audio-assets/pending-file?project={project['id']}", headers=admin["headers"]
    ).json()
    assert row["code"] not in [item["code"] for item in pending["data"]]


def test_non_audio_asset_and_unknown_asset_are_rejected(client, admin) -> None:
    project = _project(client, admin)
    image = _upload(client, admin, project, b"\x89PNG\r\n\x1a\n0000", "cover.png", "image/png")
    row = _audio(client, admin, project).json()["data"]

    wrong_kind = client.post(
        f"/api/v1/audio-assets/{row['code']}/file",
        headers=admin["headers"],
        json={"media": image["code"]},
    )
    assert wrong_kind.status_code == 422
    assert wrong_kind.json()["error"]["code"] == "audio_media_kind_mismatch"

    missing = client.post(
        f"/api/v1/audio-assets/{row['code']}/file",
        headers=admin["headers"],
        json={"media": "AS-000000"},
    )
    assert missing.status_code == 404
