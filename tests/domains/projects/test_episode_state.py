"""S6·DAT-05 验收：集状态由真实对象派生，七步进度与项目阶段自洽。"""

import subprocess
import uuid

from app.domains.projects.models import Project
from app.domains.projects.state_machine import stage_index_of
from app.infrastructure.media import MediaBinaries


def _project(client, admin, episodes: int = 1) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"eps-{uuid.uuid4().hex[:6]}",
            "name": "集状态试点",
            "episodes": episodes,
            "ratio": "9:16",
            "duration": "90 秒",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _episode(client, admin, project_id: str, number: int = 1) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": number, "title": f"第 {number} 集"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _script(client, admin, episode_id: str) -> None:
    script = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        headers=admin["headers"],
        json={"title": "第 1 集正文"},
    )
    assert script.status_code == 201, script.text
    version = client.post(
        f"/api/v1/scripts/{script.json()['data']['id']}/versions",
        headers=admin["headers"],
        json={"content": "雨夜，邮局柜台前递出一封没有寄件人的信。"},
    )
    assert version.status_code == 201, version.text


def _states(client, admin, project_id: str) -> dict:
    response = client.get(f"/api/v1/projects/{project_id}/episode-states", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def _set_status(db_session, project_id: str, status: str) -> None:
    row = db_session.get(Project, uuid.UUID(project_id))
    row.status = status
    db_session.commit()


def _video(tmp_path, name: str) -> bytes:
    target = tmp_path / name
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            MediaBinaries().require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=teal:s=160x90",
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


def _frozen_timeline(client, admin, project_id: str, episode: int = 1) -> str:
    created = client.post(
        f"/api/v1/projects/{project_id}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": episode,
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


def test_episode_states_start_blank_with_seven_steps(client, admin) -> None:
    project = _project(client, admin)
    _episode(client, admin, project["record_id"])

    payload = _states(client, admin, project["record_id"])
    rows = payload["data"]
    assert len(rows) == 1
    row = rows[0]
    assert row["status"] == "未开始"
    assert row["progress"] == "0 / 7"
    assert [step["key"] for step in row["steps"]] == [
        "script",
        "storyboard",
        "asset",
        "cut",
        "voice",
        "qc",
        "output",
    ]
    assert row["step"] == "script"
    assert row["blocks"] == []
    assert payload["meta"]["counts"]["未开始"] == 1


def test_episode_states_follow_the_project_stage(client, admin) -> None:
    project = _project(client, admin)
    episode_id = _episode(client, admin, project["record_id"])
    _script(client, admin, episode_id)

    row = _states(client, admin, project["record_id"])["data"][0]
    assert row["status"] == "进行中"
    assert row["doneSteps"] == 1
    assert row["step"] == "storyboard"
    assert row["stageIndex"] <= stage_index_of("草稿")


def test_episode_states_mark_every_episode_blocked_when_project_pauses(
    client, admin, db_session
) -> None:
    project = _project(client, admin, episodes=2)
    _episode(client, admin, project["record_id"], 1)
    _episode(client, admin, project["record_id"], 2)
    _set_status(db_session, project["record_id"], "已暂停")

    payload = _states(client, admin, project["record_id"])
    rows = payload["data"]
    assert [row["status"] for row in rows] == ["已阻塞", "已阻塞"]
    assert rows[0]["blocks"][0] == "项目当前为已暂停"
    assert payload["meta"]["blocked"] == [1, 2]


def test_episode_states_move_from_waiting_output_to_done(
    client, admin, db_session, tmp_path
) -> None:
    project = _project(client, admin)
    _episode(client, admin, project["record_id"])
    _set_status(db_session, project["record_id"], "后期制作中")
    timeline_id = _frozen_timeline(client, admin, project["record_id"])

    waiting = _states(client, admin, project["record_id"])["data"][0]
    assert waiting["status"] == "待成片"
    assert waiting["step"] == "script"

    upload = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("EP1.mp4", _video(tmp_path, "EP1.mp4"), "video/mp4")},
        data={"title": "EP1.mp4", "episode_number": "1"},
    )
    assert upload.status_code == 201, upload.text
    created = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/outputs",
        headers=admin["headers"],
        json={"timeline_version_id": timeline_id, "asset_id": upload.json()["data"]["id"]},
    )
    assert created.status_code == 201, created.text

    done = _states(client, admin, project["record_id"])["data"][0]
    assert done["status"] == "已完成"
    assert done["output"] == created.json()["data"]["record_id"]
