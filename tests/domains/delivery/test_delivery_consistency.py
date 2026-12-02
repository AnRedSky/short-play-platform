"""S5·DLV-10 验收：交付前成片、时间线与终审快照的一致性校验。"""

import subprocess
import uuid

from app.domains.projects.models import Project
from app.infrastructure.media import MediaBinaries


def _project(client, admin, db_session, episodes=2) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"con-{uuid.uuid4().hex[:6]}",
            "name": "交付一致性试点",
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


def _output(client, admin, project_id: str, episode: int, tmp_path, name: str) -> dict:
    upload = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": (name, _video(tmp_path, name), "video/mp4")},
        data={"title": name, "episode_number": str(episode)},
    )
    assert upload.status_code == 201, upload.text
    asset = upload.json()["data"]
    timelines = client.get(
        f"/api/v1/projects/{project_id}/timelines", headers=admin["headers"]
    ).json()["data"]
    frozen = next(row for row in timelines if row["ep"] == episode and row["status"] == "已冻结")
    created = client.post(
        f"/api/v1/projects/{project_id}/episodes/{episode}/outputs",
        headers=admin["headers"],
        json={"timeline_version_id": frozen["record_id"], "asset_id": asset["id"]},
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]


def _consistency(client, admin, project_id: str):
    return client.get(
        f"/api/v1/projects/{project_id}/delivery-consistency", headers=admin["headers"]
    )


def _through_review(client, admin, db_session, project_id: str) -> None:
    _set_status(db_session, project_id, "质量检测中")
    report = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={"level": "整剧级", "version": "SERIES v1", "object": "整剧"},
    )
    assert report.status_code == 201, report.text
    transition = client.post(
        f"/api/v1/projects/{project_id}/transitions",
        headers=admin["headers"],
        json={"action": "passQc"},
    )
    assert transition.status_code == 200, transition.text
    review = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        headers=admin["headers"],
        json={"result": "通过", "note": "交付前终审"},
    )
    assert review.status_code == 201, review.text


def test_consistent_project_reports_no_difference(client, admin, db_session, tmp_path) -> None:
    project = _project(client, admin, db_session)
    project_id = project["record_id"]
    for episode in (1, 2):
        _freeze(client, admin, _timeline(client, admin, project_id, episode)["record_id"])
        _output(client, admin, project_id, episode, tmp_path, f"EP{episode}.mp4")
    _through_review(client, admin, db_session, project_id)

    response = _consistency(client, admin, project_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"] == {"checked": 2, "consistent": 2, "diff_count": 0}
    assert [item["ok"] for item in body["data"]] == [True, True]

    delivered = client.post(
        f"/api/v1/projects/{project_id}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert delivered.status_code == 201, delivered.text


def test_new_frozen_timeline_makes_the_output_inconsistent(
    client, admin, db_session, tmp_path
) -> None:
    project = _project(client, admin, db_session)
    project_id = project["record_id"]
    for episode in (1, 2):
        _freeze(client, admin, _timeline(client, admin, project_id, episode)["record_id"])
        _output(client, admin, project_id, episode, tmp_path, f"EP{episode}.mp4")

    # 第 1 集又冻结了一版时间线，成片还挂在旧版上。
    _freeze(client, admin, _timeline(client, admin, project_id, 1)["record_id"])
    _through_review(client, admin, db_session, project_id)

    response = _consistency(client, admin, project_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"]["diff_count"] == 1
    first = body["data"][0]
    assert first["episode"] == 1
    assert first["ok"] is False
    assert [diff["field"] for diff in first["diffs"]] == ["timeline_latest"]
    assert "最新冻结版本已换" in first["diffs"][0]["text"]

    blocked = client.post(
        f"/api/v1/projects/{project_id}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert blocked.status_code == 409, blocked.text
    error = blocked.json()["error"]
    assert error["code"] == "DELIVERY_OUTPUT_INCONSISTENT"
    assert error["details"]["items"][0]["episode"] == 1
    assert "成片仍挂在旧版时间线上，最新冻结版本已换" in error["details"]["items"][0]["diffs"]


def test_review_without_an_episode_is_reported_before_delivery(
    client, admin, db_session, tmp_path
) -> None:
    project = _project(client, admin, db_session, episodes=1)
    project_id = project["record_id"]
    _freeze(client, admin, _timeline(client, admin, project_id, 1)["record_id"])
    _output(client, admin, project_id, 1, tmp_path, "EP1.mp4")

    # 未终审时逐集给出缺少终审的差异，而不是笼统报「清单不完整」。
    body = _consistency(client, admin, project_id).json()
    assert body["meta"]["diff_count"] == 1
    fields = [diff["field"] for diff in body["data"][0]["diffs"]]
    assert fields == ["review"]
    assert body["data"][0]["diffs"][0]["actual"] == "未终审"
