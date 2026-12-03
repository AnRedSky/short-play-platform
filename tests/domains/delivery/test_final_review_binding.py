"""终审绑定成片版本：换一版输出后旧终审不再对交付生效。

以前终审只挂在项目上，成片换版后旧结论仍然「有效」，交付出去的可能是没审过的那一版。
用例走完整链路：渲染出片 → 质检 → 终审通过 → 再产一版新输出 → 清单与交付都应拦下。
"""

import hashlib
import shutil
import subprocess
import uuid

import pytest

from app.domains.assets import service as assets_service
from app.domains.delivery import repository as delivery_repo
from app.domains.projects.models import Project
from app.infrastructure import storage

FFMPEG = shutil.which("ffmpeg")


@pytest.fixture()
def ffmpeg_binary():
    if FFMPEG is None:
        pytest.skip("ffmpeg is not installed in this environment")
    return FFMPEG


def _project_in_post(client, admin, db_session) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"rev-{uuid.uuid4().hex[:6]}", "name": "终审绑定验收"},
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "后期制作中"
    db_session.commit()
    return project


def _clip(ffmpeg: str, project: dict, name: str, label: str, db_session) -> str:
    key = storage.build_key(uuid.UUID(project["record_id"]), name)
    path = storage.resolve(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(  # noqa: S603
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=25",
            "-t",
            "1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    asset = assets_service.ensure_generated_asset(
        db_session,
        project=row,
        storage_key=key,
        mime_type="video/mp4",
        size_bytes=path.stat().st_size,
        checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
        label=label,
        actor_user_id=None,
        episode_number=1,
    )
    return asset.code


def _frozen_render(client, admin, project: dict, code: str) -> dict:
    timeline = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "tracks": [
                {
                    "kind": "video",
                    "name": "视频轨",
                    "items": [
                        {
                            "id": "V1",
                            "label": "镜头1",
                            "shot": 1,
                            "asset": code,
                            "selected": True,
                            "start": 0,
                            "end": 1000,
                        }
                    ],
                }
            ],
            "timebase": 25,
            "duration_ms": 1000,
            "note": "终审绑定验收",
        },
    )
    assert timeline.status_code == 201, timeline.text
    ref = timeline.json()["data"]["version"]
    frozen = client.post(f"/api/v1/timelines/{ref}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text
    rendered = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/render",
        headers=admin["headers"],
        json={},
    )
    assert rendered.status_code == 201, rendered.text
    return rendered.json()["data"]


def _through_qc(client, admin, project_id: str) -> None:
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/transitions",
            headers=admin["headers"],
            json={"action": "submitQc", "reason": ""},
        ).status_code
        == 200
    )
    run = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={
            "level": "单集级",
            "version": "v1",
            "object": "第 1 集",
            "checks": [],
            "note": "",
        },
    )
    assert run.status_code in (200, 201), run.text
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/transitions",
            headers=admin["headers"],
            json={"action": "passQc", "reason": ""},
        ).status_code
        == 200
    )


def test_approval_binds_the_rendered_output(client, admin, db_session, ffmpeg_binary):
    project = _project_in_post(client, admin, db_session)
    code = _clip(ffmpeg_binary, project, "REV-A.mp4", "终审片段", db_session)
    output = _frozen_render(client, admin, project, code)
    _through_qc(client, admin, project["record_id"])

    approved = client.post(
        f"/api/v1/projects/{project['record_id']}/reviews",
        headers=admin["headers"],
        json={"result": "通过", "note": "画面与字幕达标"},
    )
    assert approved.status_code == 201, approved.text
    body = approved.json()["data"]
    assert body["episodes"] == 1
    assert body["digest"]

    review = delivery_repo.latest_review(db_session, uuid.UUID(project["record_id"]))
    assert review is not None
    assert review.reviewed_outputs[0]["output"] == output["record_id"]

    checklist = client.get(
        f"/api/v1/projects/{project['record_id']}/delivery-checklist", headers=admin["headers"]
    )
    items = {row["item"]: row["status"] for row in checklist.json()["data"]}
    assert items["终审通过"] == "已就绪"


def test_new_output_makes_the_old_approval_stale(client, admin, db_session, ffmpeg_binary):
    project = _project_in_post(client, admin, db_session)
    code = _clip(ffmpeg_binary, project, "REV-B.mp4", "终审片段", db_session)
    _frozen_render(client, admin, project, code)
    _through_qc(client, admin, project["record_id"])
    assert (
        client.post(
            f"/api/v1/projects/{project['record_id']}/reviews",
            headers=admin["headers"],
            json={"result": "通过", "note": "首版通过"},
        ).status_code
        == 201
    )

    # 换一版成片：正常状态机会先退回后期，这里直接构造该状态，验证守卫对绕过同样有效。
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "后期制作中"
    db_session.commit()
    _frozen_render(client, admin, project, code)
    row.status = "已完成"
    db_session.commit()

    checklist = client.get(
        f"/api/v1/projects/{project['record_id']}/delivery-checklist", headers=admin["headers"]
    )
    items = {row["item"]: row["status"] for row in checklist.json()["data"]}
    assert items["终审通过"].startswith("终审已过期")

    delivered = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库", "note": "换版后交付"},
    )
    assert delivered.status_code == 409, delivered.text
    assert delivered.json()["error"]["code"] == "REVIEW_OUTDATED"


def test_delivered_project_keeps_final_review_item_ready(client, admin, db_session, ffmpeg_binary):
    """交付之后状态变「已交付」，清单里的「终审通过」不能跟着翻成未通过。"""
    project = _project_in_post(client, admin, db_session)
    code = _clip(ffmpeg_binary, project, "REV-C.mp4", "交付后清单", db_session)
    _frozen_render(client, admin, project, code)
    _through_qc(client, admin, project["record_id"])
    assert (
        client.post(
            f"/api/v1/projects/{project['record_id']}/reviews",
            headers=admin["headers"],
            json={"result": "通过", "note": "交付后清单用例"},
        ).status_code
        == 201
    )
    delivered = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert delivered.status_code == 201, delivered.text

    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    assert row.status == "已交付"

    checklist = client.get(
        f"/api/v1/projects/{project['record_id']}/delivery-checklist", headers=admin["headers"]
    )
    items = {item["item"]: item["status"] for item in checklist.json()["data"]}
    assert items["终审通过"] == "已就绪"
