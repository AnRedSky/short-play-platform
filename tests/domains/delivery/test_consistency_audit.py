"""S5·DAT-08 验收：成片、时间线、终审与交付包的跨对象一致性巡检。"""

import subprocess
import uuid

from app.domains.delivery.models import DeliveryPackage
from app.domains.projects.models import Project
from app.infrastructure.media import MediaBinaries


def _project(client, admin, db_session, episodes=2) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"aud-{uuid.uuid4().hex[:6]}",
            "name": "巡检试点",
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


def _video(tmp_path, name: str) -> bytes:
    target = tmp_path / name
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            MediaBinaries().require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=purple:s=160x90",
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


def _delivered(client, admin, db_session, tmp_path) -> dict:
    project = _project(client, admin, db_session)
    project_id = project["record_id"]
    for episode in (1, 2):
        timeline = client.post(
            f"/api/v1/projects/{project_id}/timelines",
            headers=admin["headers"],
            json={
                "episode_number": episode,
                "timebase": 25,
                "duration_ms": 90000,
                "tracks": [{"name": "V1", "items": [{"label": f"E{episode}-S01", "w": 30}]}],
            },
        )
        assert timeline.status_code == 201, timeline.text
        frozen = client.post(
            f"/api/v1/timelines/{timeline.json()['data']['record_id']}/freeze",
            headers=admin["headers"],
        )
        assert frozen.status_code == 200, frozen.text
        upload = client.post(
            f"/api/v1/projects/{project_id}/assets",
            headers=admin["headers"],
            files={"file": (f"EP{episode}.mp4", _video(tmp_path, f"EP{episode}.mp4"), "video/mp4")},
            data={"title": f"EP{episode}", "episode_number": str(episode)},
        )
        assert upload.status_code == 201, upload.text
        created = client.post(
            f"/api/v1/projects/{project_id}/episodes/{episode}/outputs",
            headers=admin["headers"],
            json={
                "timeline_version_id": frozen.json()["data"]["record_id"],
                "asset_id": upload.json()["data"]["id"],
            },
        )
        assert created.status_code == 201, created.text

    row = db_session.get(Project, uuid.UUID(project_id))
    row.status = "质量检测中"
    db_session.commit()
    report = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={"level": "整剧级", "version": "SERIES v1", "object": "整剧"},
    )
    assert report.status_code == 201, report.text
    client.post(
        f"/api/v1/projects/{project_id}/transitions",
        headers=admin["headers"],
        json={"action": "passQc"},
    )
    review = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        headers=admin["headers"],
        json={"result": "通过", "note": "巡检前终审"},
    )
    assert review.status_code == 201, review.text
    package = client.post(
        f"/api/v1/projects/{project_id}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert package.status_code == 201, package.text
    return {"project": project, "package": package.json()["data"]}


def _audit(client, admin, project_id: str, notify: bool = False):
    return client.post(
        "/api/v1/consistency-audits",
        headers=admin["headers"],
        params={"project": project_id, "notify": str(notify).lower()},
    )


def test_audit_reports_no_difference_for_a_clean_delivered_project(
    client, admin, db_session, tmp_path
) -> None:
    data = _delivered(client, admin, db_session, tmp_path)
    response = _audit(client, admin, data["project"]["record_id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"]["findings"] == 0
    assert body["meta"]["blockers"] == 0
    assert body["data"] == []


def test_audit_names_a_stale_package_and_notifies_the_owner(
    client, admin, db_session, tmp_path
) -> None:
    data = _delivered(client, admin, db_session, tmp_path)
    package = db_session.get(DeliveryPackage, uuid.UUID(data["package"]["record_id"]))
    manifest = dict(package.manifest or {})
    items = [dict(item) for item in manifest.get("items") or []]
    items[0]["checksum"] = "0" * 64
    manifest["items"] = items
    package.manifest = manifest
    db_session.commit()

    response = _audit(client, admin, data["project"]["record_id"], notify=True)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"]["blockers"] == 1
    assert body["meta"]["notified"] == 1
    finding = body["data"][0]
    assert finding["code"] == "PACKAGE_CHECKSUM_STALE"
    assert finding["level"] == "阻断"
    assert finding["episode"] == 1
    assert "校验和与当前成片不一致" in finding["text"]


def test_export_writes_a_table_ready_difference_list(
    client, admin, db_session, tmp_path
) -> None:
    data = _delivered(client, admin, db_session, tmp_path)
    package = db_session.get(DeliveryPackage, uuid.UUID(data["package"]["record_id"]))
    manifest = dict(package.manifest or {})
    manifest["items"] = []
    package.manifest = manifest
    db_session.commit()

    response = client.get(
        "/api/v1/consistency-audits/export",
        headers=admin["headers"],
        params={"project": data["project"]["record_id"]},
    )
    assert response.status_code == 200, response.text
    assert response.content.startswith("\ufeff".encode())
    text = response.content.decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0] == "项目编号,项目名称,集号,检查项,等级,说明"
    assert len(lines) == 3
    assert "PACKAGE_EPISODE_MISSING" in text
    assert "阻断" in text
    assert "attachment" in response.headers["content-disposition"]
