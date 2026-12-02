"""S5·DLV-09 验收：人工成片的来源标记、独立质检与交付拦截。"""

import subprocess
import uuid

from app.domains.projects.models import Project
from app.infrastructure.media import MediaBinaries


def _project(client, admin, db_session, episodes=2) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"man-{uuid.uuid4().hex[:6]}",
            "name": "人工成片试点",
            "episodes": episodes,
            "ratio": "9:16",
            "duration": "90 秒",
        },
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "后期制作中"
    db_session.commit()
    return project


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
            "color=c=green:s=160x90",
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


def _timeline(client, admin, project_id: str, episode: int) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": episode,
            "timebase": 25,
            "duration_ms": 90000,
            "tracks": [{"name": "V1", "items": [{"label": f"E{episode}-S01", "w": 30}]}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _freeze(client, admin, timeline_id: str) -> dict:
    response = client.post(f"/api/v1/timelines/{timeline_id}/freeze", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _manual(client, admin, project_id: str, episode: int, tmp_path, name: str):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/{episode}/outputs/manual",
        headers=admin["headers"],
        files={"file": (name, _video(tmp_path, name), "video/mp4")},
        data={"title": f"第 {episode} 集人工成片", "note": "剪辑师外出"},
    )


def _qc(client, admin, output_id: str, result: str = "PASS"):
    return client.post(
        f"/api/v1/episode-outputs/{output_id}/quality",
        headers=admin["headers"],
        json={
            "checks": [
                {"rule_code": "Q-E01", "status": result},
                {"rule_code": "Q-E03", "status": "PASS"},
            ],
            "note": "人工成片独立质检",
        },
    )


def _system_output(client, admin, project_id: str, episode: int, tmp_path):
    """系统渲染口径的对照集：走常规「上传素材 + 登记成片」链路。"""
    upload = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": (f"EP{episode}.mp4", _video(tmp_path, f"sys{episode}.mp4"), "video/mp4")},
        data={"title": f"EP{episode}", "episode_number": str(episode)},
    )
    assert upload.status_code == 201, upload.text
    asset = upload.json()["data"]
    timeline = client.get(
        f"/api/v1/projects/{project_id}/timelines", headers=admin["headers"]
    ).json()["data"]
    frozen = next(
        row for row in timeline if row["ep"] == episode and row["status"] == "已冻结"
    )
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes/{episode}/outputs",
        headers=admin["headers"],
        json={"timeline_version_id": frozen["record_id"], "asset_id": asset["id"]},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_manual_output_is_marked_and_needs_a_frozen_timeline(
    client, admin, db_session, tmp_path
) -> None:
    project = _project(client, admin, db_session)
    project_id = project["record_id"]

    no_timeline = _manual(client, admin, project_id, 1, tmp_path, "EP1.mp4")
    assert no_timeline.status_code == 409, no_timeline.text
    assert no_timeline.json()["error"]["code"] == "TIMELINE_NOT_FROZEN"

    timeline = _timeline(client, admin, project_id, 1)
    draft_only = _manual(client, admin, project_id, 1, tmp_path, "EP1.mp4")
    assert draft_only.status_code == 409
    assert draft_only.json()["error"]["code"] == "TIMELINE_NOT_FROZEN"

    frozen = _freeze(client, admin, timeline["record_id"])
    created = _manual(client, admin, project_id, 1, tmp_path, "EP1.mp4")
    assert created.status_code == 201, created.text
    output = created.json()["data"]
    assert output["source"] == "人工上传"
    assert output["source_text"] == "人工上传"
    assert output["qc_result"] == "待检"
    assert output["timeline"] == frozen["version"]
    assert output["size_bytes"] and output["checksum"]

    again = _manual(client, admin, project_id, 1, tmp_path, "EP1.mp4")
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "OUTPUT_ALREADY_EXISTS"


def test_manual_output_without_qc_blocks_delivery(client, admin, db_session, tmp_path) -> None:
    project = _project(client, admin, db_session)
    project_id = project["record_id"]
    timeline = _freeze(client, admin, _timeline(client, admin, project_id, 1)["record_id"])
    created = _manual(client, admin, project_id, 1, tmp_path, "EP1.mp4")
    assert created.status_code == 201, created.text
    output_id = created.json()["data"]["record_id"]
    assert timeline["status"] == "已冻结"

    _set_status(db_session, project_id, "质量检测中")
    failed = _qc(client, admin, output_id, result="FAIL")
    assert failed.status_code == 201, failed.text
    assert failed.json()["data"]["qc_result"] == "不通过"

    _set_status(db_session, project_id, "已完成")
    checklist = client.get(
        f"/api/v1/projects/{project_id}/delivery-checklist", headers=admin["headers"]
    )
    assert checklist.status_code == 200
    row = {item["item"]: item for item in checklist.json()["data"]}
    assert row["人工成片独立质检"]["required"] is True
    assert row["人工成片独立质检"]["status"] == "待质检：第 1 集"

    blocked = client.post(
        f"/api/v1/projects/{project_id}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["error"]["code"] == "DELIVERY_CHECKLIST_INCOMPLETE"
    assert blocked.json()["error"]["details"]["episodes"] == [1]


def test_manual_output_passing_qc_delivers_with_source_in_manifest(
    client, admin, db_session, tmp_path
) -> None:
    project = _project(client, admin, db_session)
    project_id = project["record_id"]
    for episode in (1, 2):
        _freeze(client, admin, _timeline(client, admin, project_id, episode)["record_id"])

    manual = _manual(client, admin, project_id, 1, tmp_path, "EP1.mp4")
    assert manual.status_code == 201, manual.text
    output_id = manual.json()["data"]["record_id"]

    system_render = _system_output(client, admin, project_id, 2, tmp_path)
    assert system_render["source"] == "系统渲染"

    _set_status(db_session, project_id, "质量检测中")
    passed = _qc(client, admin, output_id)
    assert passed.status_code == 201, passed.text
    body = passed.json()["data"]
    assert body["qc_result"] == "通过"
    assert body["quality_report"]

    series = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={"level": "整剧级", "version": "SERIES v1", "object": "整剧"},
    )
    assert series.status_code == 201, series.text
    transition = client.post(
        f"/api/v1/projects/{project_id}/transitions",
        headers=admin["headers"],
        json={"action": "passQc"},
    )
    assert transition.status_code == 200, transition.text
    review = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        headers=admin["headers"],
        json={"result": "通过", "note": "人工片已单独质检"},
    )
    assert review.status_code == 201, review.text

    package = client.post(
        f"/api/v1/projects/{project_id}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert package.status_code == 201, package.text
    items = package.json()["data"]["manifest"]["items"]
    by_episode = {item["episode"]: item for item in items}
    assert by_episode[1]["source"] == "人工上传"
    assert by_episode[1]["quality"] == "通过"
    assert by_episode[2]["source"] == "系统渲染"
