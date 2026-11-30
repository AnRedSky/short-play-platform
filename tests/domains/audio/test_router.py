"""B-34 acceptance: 音色档案、音频资产与字幕轨的真实接口。"""

import uuid
from datetime import date, timedelta


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"au-{uuid.uuid4().hex[:6]}", "name": "Audio Pilot", "budget": 100},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _future(days: int = 30) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _voice(client, admin, project, **overrides):
    body = {
        "project": project["id"],
        "character_name": "顾沉",
        "language": "普通话",
        "timbre": "低沉男声",
        "rate": "0.92",
        "emotion_range": "克制到爆发",
        "coverage": "全片对白",
        "rights_note": "授权书 AU-2026-011，商用范围含短剧分发",
        "rights_expires_on": _future(),
    }
    body.update(overrides)
    return client.post("/api/v1/voice-profiles", headers=admin["headers"], json=body)


def test_voice_profile_is_listed_by_project_and_rejects_duplicate(client, admin) -> None:
    project = _project(client, admin)
    created = _voice(client, admin, project)
    assert created.status_code == 201, created.text
    profile = created.json()["data"]
    assert profile["code"].startswith("VO-")
    assert profile["status"] == "启用"
    assert profile["rights_blocked"] is False

    listed = client.get(
        f"/api/v1/voice-profiles?project={project['id']}", headers=admin["headers"]
    ).json()
    assert [row["code"] for row in listed["data"]] == [profile["code"]]
    assert listed["meta"]["total"] == 1

    duplicate = _voice(client, admin, project)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "voice_profile_exists"


def test_voice_profile_requires_future_rights_and_tracks_updates(client, admin) -> None:
    project = _project(client, admin)
    expired = _voice(
        client, admin, project, rights_expires_on=(date.today() - timedelta(days=1)).isoformat()
    )
    assert expired.status_code == 422
    assert expired.json()["error"]["code"] == "rights_expiry_in_past"

    created = _voice(client, admin, project, character_name="苏眠", timbre="清亮女声")
    code = created.json()["data"]["code"]
    updated = client.patch(
        f"/api/v1/voice-profiles/{code}",
        headers=admin["headers"],
        json={"rights_note": "补充续签条款", "rights_expires_on": _future(10)},
    )
    assert updated.status_code == 200, updated.text
    payload = updated.json()["data"]
    assert payload["rights_expires_on"] == _future(10)
    assert payload["rights_note"] == "补充续签条款"


def test_audio_asset_registration_and_rights_update(client, admin) -> None:
    project = _project(client, admin)
    created = client.post(
        "/api/v1/audio-assets",
        headers=admin["headers"],
        json={
            "project": project["id"],
            "kind": "配乐",
            "name": "雨夜主题",
            "source": "版权曲库",
            "rights_note": "曲库授权 2026-07",
            "rights_expires_on": _future(60),
            "used_in": "E1 开场",
            "mix_note": "−18 LUFS",
        },
    )
    assert created.status_code == 201, created.text
    asset = created.json()["data"]
    assert asset["code"].startswith("AU-")
    assert asset["status"] == "待审核"

    renewed = client.patch(
        f"/api/v1/audio-assets/{asset['code']}",
        headers=admin["headers"],
        json={"rights_note": "续签到明年", "rights_expires_on": _future(180)},
    )
    assert renewed.status_code == 200, renewed.text
    assert renewed.json()["data"]["rights_expires_on"] == _future(180)

    listed = client.get(
        f"/api/v1/audio-assets?project={project['id']}", headers=admin["headers"]
    ).json()
    assert [row["code"] for row in listed["data"]] == [asset["code"]]


def test_subtitle_tracks_are_scoped_to_project(client, admin) -> None:
    project = _project(client, admin)
    empty = client.get(
        f"/api/v1/subtitles?project={project['id']}", headers=admin["headers"]
    ).json()
    assert empty["data"] == []
    assert empty["meta"]["total"] == 0

    unknown = client.get("/api/v1/subtitles?project=SP-404404", headers=admin["headers"])
    assert unknown.status_code == 404
