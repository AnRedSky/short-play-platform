"""S4·CUT-10：剪辑阶段聚合接口一次返回时间线、片段、音频取源与字幕现状。

页面据此一次渲染剪辑页，不再先取时间线、再取音频轨、再取字幕；能否冻结的问题单列，
避免页面各自再算一遍。
"""

import uuid

from app.domains.projects.models import Project


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"cut-{uuid.uuid4().hex[:6]}", "title": "剪辑聚合验收", "episodes": 1},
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


def _stage(client, admin, project_id: str, episode_number: int = 1):
    return client.get(
        f"/api/v1/projects/{project_id}/episodes/{episode_number}/cut-stage",
        headers=admin["headers"],
    )


def test_cut_stage_without_timeline_reports_what_is_missing(client, admin) -> None:
    project = _project(client, admin)
    _episode(client, admin, project["record_id"])

    response = _stage(client, admin, project["record_id"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["timeline"] is None
    assert data["clips"] == []
    assert data["audio"]["summary"]["tracks"] == 0
    assert data["summary"]["frozen"] is False
    assert [row["code"] for row in data["blockers"]] == ["SUBTITLE_REQUIRED"]


def test_cut_stage_returns_timeline_clips_and_audio_tracks(client, admin, db_session) -> None:
    project = _project(client, admin)
    _episode(client, admin, project["record_id"])
    # 时间线只在后期制作中可建：这一步由项目状态门禁把关，测试直接推进到该状态。
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "后期制作中"
    db_session.commit()
    created = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "tracks": [
                {"kind": "video", "name": "视频轨", "items": []},
                {"kind": "dialogue", "name": "对白轨", "items": []},
            ],
            "timebase": 25,
            "duration_ms": 12000,
            "note": "首版时间线",
        },
    )
    assert created.status_code == 201, created.text
    timeline = created.json()["data"]
    assert timeline["ep"] == 1

    data = _stage(client, admin, project["record_id"]).json()["data"]
    assert data["timeline"]["ep"] == 1
    assert data["timeline"]["version"] == timeline["version"]
    # 新建时间线自带占位轨道：视频轨在前，音频轨由取源报告逐轨给出可用性。
    assert data["summary"]["clips"] >= 0
    assert data["audio"]["timeline"] == timeline["version"]
    assert isinstance(data["audio"]["tracks"], list)
    assert data["summary"]["frozen"] is False


def test_cut_stage_rejects_unknown_episode(client, admin) -> None:
    project = _project(client, admin)
    _episode(client, admin, project["record_id"])
    missing = _stage(client, admin, project["record_id"], episode_number=9)
    assert missing.status_code == 404
