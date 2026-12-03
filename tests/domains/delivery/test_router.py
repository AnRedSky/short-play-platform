"""B-08 acceptance: freeze, outputs, final review and immutable delivery package."""

import hashlib
import subprocess
import uuid
from pathlib import Path

from app.domains.delivery.models import DeliveryPackage, TimelineVersion
from app.domains.projects.models import Project
from app.infrastructure import storage
from app.infrastructure.media import MediaBinaries


def _project(client, admin, db_session, episodes=2) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"del-{uuid.uuid4().hex[:6]}",
            "name": "Delivery Pilot",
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


def _timeline(client, admin, project_id, episode_number):
    payload = {
        "episode_number": episode_number,
        "timebase": 25,
        "duration_ms": 90000,
        "tracks": [
            {"name": "V1", "items": [{"label": f"E{episode_number}-S01", "w": 30}]},
            {"name": "A1", "items": [{"label": f"E{episode_number}-A01", "w": 30}]},
        ],
        "note": "post timeline",
    }
    response = client.post(
        f"/api/v1/projects/{project_id}/timelines", headers=admin["headers"], json=payload
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _freeze(client, admin, timeline_id):
    response = client.post(f"/api/v1/timelines/{timeline_id}/freeze", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _video(tmp_path: Path, name: str) -> bytes:
    binaries = MediaBinaries()
    target = tmp_path / name
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            binaries.require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=160x90",
            "-t",
            "1",
            "-r",
            "25",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target.read_bytes()


def _upload_video(client, admin, project_id, tmp_path, episode_number):
    response = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={
            "file": (
                f"EP{episode_number}.mp4",
                _video(tmp_path, f"ep{episode_number}.mp4"),
                "video/mp4",
            )
        },
        data={"title": f"EP{episode_number}"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _output(client, admin, project_id, episode_number, timeline_id, asset_id):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/{episode_number}/outputs",
        headers=admin["headers"],
        json={"timeline_version_id": timeline_id, "asset_id": asset_id, "note": "output"},
    )


def _batch(client, admin, project_id, items, note=""):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/outputs/batch",
        headers=admin["headers"],
        json={"items": items, "note": note},
    )


def test_batch_output_pairs_timeline_and_asset_per_episode(client, admin, db_session, tmp_path):
    project = _project(client, admin, db_session, episodes=2)
    project_id = project["record_id"]
    first_timeline = _freeze(client, admin, _timeline(client, admin, project_id, 1)["record_id"])
    _upload_video(client, admin, project_id, tmp_path, 1)
    _upload_video(client, admin, project_id, tmp_path, 2)

    response = _batch(client, admin, project_id, [{"episode_number": 1}, {"episode_number": 2}])
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert body["requested"] == 2
    assert body["created"] == 1
    assert body["failed_count"] == 1
    assert body["items"][0]["no"] == 1
    assert body["items"][0]["timeline"] == first_timeline["id"]
    failed = body["failed"][0]
    assert failed["episode_number"] == 2
    assert failed["code"] == "CONFLICT"
    assert "时间线" in failed["message"]

    # 第 1 集已输出，项目成片数随之为 1，第 2 集不受影响
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    db_session.refresh(row)
    assert row.done_episodes == 1

    _freeze(client, admin, _timeline(client, admin, project_id, 2)["record_id"])
    retry = _batch(client, admin, project_id, [{"episode_number": 2}])
    assert retry.status_code == 200, retry.text
    assert retry.json()["data"]["created"] == 1
    assert retry.json()["data"]["failed"] == []


def test_batch_output_reports_duplicates_without_touching_other_episodes(
    client, admin, db_session, tmp_path
):
    project = _project(client, admin, db_session, episodes=3)
    project_id = project["record_id"]
    for episode in (1, 2):
        _freeze(client, admin, _timeline(client, admin, project_id, episode)["record_id"])
        _upload_video(client, admin, project_id, tmp_path, episode)

    first = _batch(client, admin, project_id, [{"episode_number": 1}])
    assert first.status_code == 200 and first.json()["data"]["created"] == 1

    response = _batch(
        client, admin, project_id, [{"episode_number": 1}, {"episode_number": 2}]
    )
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert body["created"] == 1
    assert body["items"][0]["no"] == 2
    assert body["failed"][0]["code"] == "OUTPUT_ALREADY_EXISTS"

    # 未指定素材与时间线时，缺成片素材的集要给出明确原因；换一个没有素材的项目验证
    empty_project = _project(client, admin, db_session, episodes=1)
    empty_id = empty_project["record_id"]
    _freeze(client, admin, _timeline(client, admin, empty_id, 1)["record_id"])
    missing = _batch(client, admin, empty_id, [{"episode_number": 1}])
    assert missing.status_code == 200, missing.text
    assert missing.json()["data"]["created"] == 0
    assert missing.json()["data"]["failed"][0]["code"] == "ASSET_FILE_MISSING"


def test_batch_output_rejects_empty_items(client, admin, db_session):
    project = _project(client, admin, db_session)
    response = _batch(client, admin, project["record_id"], [])
    assert response.status_code == 422


def _quality_pass(client, admin, db_session, project):
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "质量检测中"
    db_session.commit()
    report = client.post(
        f"/api/v1/projects/{project['record_id']}/quality/runs",
        headers=admin["headers"],
        json={"level": "整剧级", "version": "SERIES v1", "object": "whole series"},
    )
    assert report.status_code == 201, report.text
    transition = client.post(
        f"/api/v1/projects/{project['record_id']}/transitions",
        headers=admin["headers"],
        json={"action": "passQc"},
    )
    assert transition.status_code == 200, transition.text
    return report.json()["data"]


def _final_approve(client, admin, project_id, note="final ok"):
    response = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        headers=admin["headers"],
        json={"result": "通过", "note": note},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _prepare_complete_project(client, admin, db_session, tmp_path):
    project = _project(client, admin, db_session)
    timelines = []
    assets = []
    outputs = []
    for episode in (1, 2):
        timeline = _timeline(client, admin, project["record_id"], episode)
        timeline = _freeze(client, admin, timeline["record_id"])
        timelines.append(timeline)
        asset = _upload_video(client, admin, project["record_id"], tmp_path, episode)
        assets.append(asset)
        output = _output(
            client, admin, project["record_id"], episode, timeline["record_id"], asset["id"]
        )
        assert output.status_code == 201, output.text
        outputs.append(output.json()["data"])
    _quality_pass(client, admin, db_session, project)
    review = _final_approve(client, admin, project["record_id"])
    return project, timelines, assets, outputs, review


def test_timeline_freeze_is_idempotent_and_history_is_preserved(client, admin, db_session):
    project = _project(client, admin, db_session)
    first = _timeline(client, admin, project["record_id"], 1)
    assert first["status"] == "编辑中"
    frozen = _freeze(client, admin, first["record_id"])
    assert frozen["status"] == "已冻结"
    assert frozen["checksum"] == first["checksum"]
    assert frozen["trackItems"] == first["trackItems"]

    again = _freeze(client, admin, first["record_id"])
    assert again["status"] == "已冻结"
    assert again["frozenAt"] == frozen["frozenAt"]

    second = _timeline(client, admin, project["record_id"], 1)
    assert second["versionNumber"] == 2
    old = client.get(f"/api/v1/timelines/{first['record_id']}", headers=admin["headers"])
    assert old.status_code == 200
    assert old.json()["data"]["status"] == "已冻结"
    assert old.json()["data"]["checksum"] == frozen["checksum"]
    assert old.json()["data"]["trackItems"] == frozen["trackItems"]


def test_output_requires_a_frozen_timeline_and_is_unique(client, admin, db_session, tmp_path):
    project = _project(client, admin, db_session)
    timeline = _timeline(client, admin, project["record_id"], 1)
    asset = _upload_video(client, admin, project["record_id"], tmp_path, 1)

    rejected = _output(client, admin, project["record_id"], 1, timeline["record_id"], asset["id"])
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["error"]["code"] == "TIMELINE_NOT_FROZEN"

    frozen = _freeze(client, admin, timeline["record_id"])
    created = _output(client, admin, project["record_id"], 1, frozen["record_id"], asset["id"])
    assert created.status_code == 201, created.text
    output = created.json()["data"]
    assert output["status"] == "已输出"
    assert output["timeline"] == frozen["version"]
    assert output["checksum"] == asset["checksum"]

    duplicate = _output(client, admin, project["record_id"], 1, frozen["record_id"], asset["id"])
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "OUTPUT_ALREADY_EXISTS"

    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    assert row.done_episodes == 1


def test_final_review_requires_quality_pass_and_rolls_back_on_reject(
    client, admin, db_session
):
    project = _project(client, admin, db_session)
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "待最终审核"
    db_session.commit()

    missing = client.post(
        f"/api/v1/projects/{project['record_id']}/reviews",
        headers=admin["headers"],
        json={"result": "通过", "note": "no report"},
    )
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "FINAL_REVIEW_QUALITY_NOT_PASSED"

    _quality_pass(client, admin, db_session, project)
    rejected = client.post(
        f"/api/v1/projects/{project['record_id']}/reviews",
        headers=admin["headers"],
        json={"result": "退回", "note": "need recut"},
    )
    assert rejected.status_code == 201, rejected.text
    assert rejected.json()["data"]["result"] == "退回"
    refreshed = client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    ).json()["data"]
    assert refreshed["status"] == "后期制作中"


def test_delivery_is_blocked_until_the_required_checklist_is_ready(client, admin, db_session):
    project = _project(client, admin, db_session)
    not_complete = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert not_complete.status_code == 409
    assert not_complete.json()["error"]["code"] == "DELIVERY_PROJECT_NOT_COMPLETED"

    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "已完成"
    db_session.commit()
    checklist = client.get(
        f"/api/v1/projects/{project['record_id']}/delivery-checklist",
        headers=admin["headers"],
    )
    assert checklist.status_code == 200
    assert checklist.json()["meta"]["ready"] is False

    incomplete = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert incomplete.status_code == 409
    assert incomplete.json()["error"]["code"] == "DELIVERY_CHECKLIST_INCOMPLETE"


def test_delivery_freezes_a_checksummed_package_and_cannot_be_overwritten(
    client, admin, db_session, tmp_path
):
    project, timelines, assets, outputs, review = _prepare_complete_project(
        client, admin, db_session, tmp_path
    )
    checklist = client.get(
        f"/api/v1/projects/{project['record_id']}/delivery-checklist",
        headers=admin["headers"],
    )
    assert checklist.status_code == 200
    assert checklist.json()["meta"]["ready"] is True

    delivered = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库", "note": "final package"},
    )
    assert delivered.status_code == 201, delivered.text
    package = delivered.json()["data"]
    assert package["status"] == "已冻结"
    assert package["frozen"] is True
    assert package["episodes"] == 2
    assert package["files"] == 2
    assert len(package["checksum"]) == 64
    assert [item["episode"] for item in package["manifest"]["items"]] == [1, 2]

    download = client.get(
        f"/api/v1/deliveries/{package['record_id']}/download", headers=admin["headers"]
    )
    assert download.status_code == 200
    assert hashlib.sha256(download.content).hexdigest() == package["checksum"]
    assert b"manifest.json" in download.content

    refreshed = client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    ).json()["data"]
    assert refreshed["status"] == "已交付"
    assert refreshed["delivered"] == 2

    second = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "DELIVERY_ALREADY_FROZEN"

    late_timeline = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "timebase": 25,
            "duration_ms": 90000,
            "tracks": [{"name": "V1", "items": []}],
        },
    )
    assert late_timeline.status_code == 409
    frozen = client.get(f"/api/v1/timelines/{timelines[0]['record_id']}", headers=admin["headers"])
    assert frozen.json()["data"]["status"] == "已冻结"
    assert frozen.json()["data"]["checksum"] == timelines[0]["checksum"]


def test_download_detects_a_tampered_package(client, admin, db_session, tmp_path):
    project, *_ = _prepare_complete_project(client, admin, db_session, tmp_path)
    package = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    ).json()["data"]
    row = db_session.get(DeliveryPackage, uuid.UUID(package["record_id"]))
    target = storage.path_of(row.storage_key)
    target.write_bytes(b"corrupted")
    rejected = client.get(
        f"/api/v1/deliveries/{package['record_id']}/download", headers=admin["headers"]
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "DELIVERY_CHECKSUM_MISMATCH"



def test_track_dictionary_lists_canonical_track_kinds(client, admin):
    listed = client.get("/api/v1/tracks", headers=admin["headers"])
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    kinds = [row["kind"] for row in rows]
    assert kinds[0] == "video"
    assert "subtitle" in kinds
    assert all(row["name"] and row["tone"] for row in rows)


def test_timeline_rebuild_recounts_clips_and_detects_stale_references(client, admin, db_session):
    project = _project(client, admin, db_session)
    timeline = _timeline(client, admin, project["record_id"], 1)
    assert timeline["clips"] == 2

    row = db_session.get(TimelineVersion, uuid.UUID(timeline["record_id"]))
    row.tracks = [
        {
            "name": "V1",
            "items": [
                {"label": "E1-S01", "asset": "素材-000001"},
                {"label": "E1-S02", "asset": "素材-999999"},
            ],
        },
        {"name": "A1", "items": [{"label": "E1-A01"}]},
    ]
    db_session.commit()

    rebuilt = client.post(
        f"/api/v1/timelines/{timeline['id']}/rebuild", headers=admin["headers"]
    )
    assert rebuilt.status_code == 200, rebuilt.text
    data = rebuilt.json()["data"]
    assert data["tracks"] == 2
    assert data["clips"] == 3
    assert data["stale"] == 2
    assert data["checksum"] != timeline["checksum"]

    frozen = _freeze(client, admin, timeline["record_id"])
    rejected = client.post(
        f"/api/v1/timelines/{timeline['id']}/rebuild", headers=admin["headers"]
    )
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["error"]["code"] == "TIMELINE_NOT_DRAFT"
    assert frozen["status"] == "已冻结"


def test_timeline_ref_accepts_the_business_code_from_the_list(client, admin, db_session):
    """列表把业务编号放在 id、内部标识放在 record_id，读与冻结两条路径都要认业务编号。"""
    project = _project(client, admin, db_session)
    timeline = _timeline(client, admin, project["record_id"], 1)

    read = client.get(f"/api/v1/timelines/{timeline['id']}", headers=admin["headers"])
    assert read.status_code == 200, read.text
    assert read.json()["data"]["record_id"] == timeline["record_id"]

    frozen = client.post(f"/api/v1/timelines/{timeline['id']}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text
    assert frozen.json()["data"]["status"] == "已冻结"

    again = client.get(f"/api/v1/timelines/{timeline['record_id']}", headers=admin["headers"])
    assert again.json()["data"]["status"] == "已冻结"

    missing = client.get("/api/v1/timelines/TL-NOT-EXIST", headers=admin["headers"])
    assert missing.status_code == 404


def test_delivery_ref_accepts_the_business_code_for_read_and_download(
    client, admin, db_session, tmp_path
):
    project, *_ = _prepare_complete_project(client, admin, db_session, tmp_path)
    package = client.post(
        f"/api/v1/projects/{project['record_id']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    ).json()["data"]

    read = client.get(f"/api/v1/deliveries/{package['id']}", headers=admin["headers"])
    assert read.status_code == 200, read.text
    assert read.json()["data"]["record_id"] == package["record_id"]

    download = client.get(
        f"/api/v1/deliveries/{package['id']}/download", headers=admin["headers"]
    )
    assert download.status_code == 200, download.text
    assert hashlib.sha256(download.content).hexdigest() == package["checksum"]

    missing = client.get("/api/v1/deliveries/DP-NOT-EXIST/download", headers=admin["headers"])
    assert missing.status_code == 404

def test_timeline_brings_its_episode_into_the_episode_list(client, admin, db_session):
    """剪辑先开工时补建分集：分集清单要能看见这条时间线所属的那一集。"""
    project = _project(client, admin, db_session, episodes=2)
    project_id = project["record_id"]

    before = client.get(f"/api/v1/projects/{project_id}/episodes", headers=admin["headers"])
    assert before.status_code == 200, before.text
    assert before.json()["data"] == []

    _timeline(client, admin, project_id, 2)
    after = client.get(f"/api/v1/projects/{project_id}/episodes", headers=admin["headers"])
    rows = after.json()["data"]
    assert [row["episode_number"] for row in rows] == [2]
    assert rows[0]["title"] == "第 2 集"
    assert rows[0]["status"] == "draft"

    # 同一集再建一版时间线，不能重复建集。
    _timeline(client, admin, project_id, 2)
    again = client.get(f"/api/v1/projects/{project_id}/episodes", headers=admin["headers"])
    assert len(again.json()["data"]) == 1


def test_timeline_keeps_an_existing_episode_untouched(client, admin, db_session):
    """分集先建好时，建时间线不能改名、改状态。"""
    project = _project(client, admin, db_session, episodes=1)
    project_id = project["record_id"]
    created = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集 · 开头", "synopsis": "开场"},
    )
    assert created.status_code == 201, created.text

    _timeline(client, admin, project_id, 1)
    listed = client.get(
        f"/api/v1/projects/{project_id}/episodes", headers=admin["headers"]
    )
    rows = listed.json()["data"]
    assert rows[0]["title"] == "第一集 · 开头"
    assert rows[0]["synopsis"] == "开场"
