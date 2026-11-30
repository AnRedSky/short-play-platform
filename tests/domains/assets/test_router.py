import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from app.infrastructure.media import MediaBinaries


def _png(tmp_path: Path, name: str, color: str = "red", size: str = "320x240") -> bytes:
    binaries = MediaBinaries()
    target = tmp_path / name
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            binaries.require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s={size}",
            "-frames:v",
            "1",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target.read_bytes()


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"asset-{uuid.uuid4().hex[:6]}", "title": "Asset Pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _upload(client, admin, project_id, data: bytes, filename="frame.png", mime="image/png"):
    return client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": (filename, data, mime)},
        data={"title": filename},
    )


def test_upload_records_metadata_and_keeps_body_out_of_the_database(client, admin, tmp_path):
    assert shutil.which(MediaBinaries().ffprobe or "") is not None
    project = _project(client, admin)
    payload = _png(tmp_path, "red.png")
    response = _upload(client, admin, project["record_id"], payload)
    assert response.status_code == 201, response.text
    asset = response.json()["data"]
    assert asset["kind"] == "image"
    assert asset["mime_type"] == "image/png"
    assert asset["size_bytes"] == len(payload)
    assert len(asset["checksum"]) == 64
    assert asset["width"] == 320
    assert asset["height"] == 240
    assert asset["storage_key"].startswith(f"assets/{project['record_id']}/")

    listing = client.get(
        f"/api/v1/projects/{project['record_id']}/assets", headers=admin["headers"]
    )
    assert listing.status_code == 200
    assert [row["id"] for row in listing.json()["data"]] == [asset["id"]]


def test_download_returns_the_stored_bytes(client, admin, tmp_path):
    project = _project(client, admin)
    payload = _png(tmp_path, "blue.png", color="blue")
    asset = _upload(client, admin, project["record_id"], payload).json()["data"]
    response = client.get(f"/api/v1/assets/{asset['id']}/download", headers=admin["headers"])
    assert response.status_code == 200
    assert response.content == payload


def test_new_version_is_numbered_and_tracked(client, admin, tmp_path):
    project = _project(client, admin)
    asset = _upload(client, admin, project["record_id"], _png(tmp_path, "a.png")).json()["data"]
    second = _png(tmp_path, "b.png", color="green")
    response = client.post(
        f"/api/v1/assets/{asset['id']}/versions",
        headers=admin["headers"],
        files={"file": ("b.png", second, "image/png")},
        data={"note": "retake"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["data"]["version_number"] == 2

    detail = client.get(f"/api/v1/assets/{asset['id']}", headers=admin["headers"]).json()["data"]
    assert [version["version_number"] for version in detail["versions"]] == [1, 2]
    assert detail["versions"][1]["note"] == "retake"


def test_slideshow_export_produces_a_verified_mp4_asset(client, admin, tmp_path):
    project = _project(client, admin)
    first = _upload(
        client, admin, project["record_id"], _png(tmp_path, "one.png", color="red")
    ).json()["data"]
    second = _upload(
        client, admin, project["record_id"], _png(tmp_path, "two.png", color="blue")
    ).json()["data"]

    response = client.post(
        f"/api/v1/projects/{project['record_id']}/exports",
        headers=admin["headers"],
        json={
            "asset_ids": [first["id"], second["id"]],
            "width": 320,
            "height": 240,
            "fps": 25,
            "seconds_per_image": 1.0,
            "title": "Pilot export",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["job"]["status"] == "succeeded"
    video = body["asset"]
    assert video["kind"] == "video"
    assert video["mime_type"] == "video/mp4"
    assert video["size_bytes"] > 0
    assert video["duration_ms"] == pytest.approx(2000, abs=250)
    assert video["width"] == 320
    assert video["height"] == 240

    download = client.get(f"/api/v1/assets/{video['id']}/download", headers=admin["headers"])
    assert download.status_code == 200
    assert download.content[4:12] == b"ftypisom" or b"ftyp" in download.content[:16]


def test_export_rejects_non_image_assets(client, admin, tmp_path):
    project = _project(client, admin)
    document = _upload(
        client, admin, project["record_id"], b"plain text", filename="notes.txt", mime="text/plain"
    ).json()["data"]
    assert document["kind"] == "document"
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/exports",
        headers=admin["headers"],
        json={"asset_ids": [document["id"]]},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_upload_is_denied_for_non_project_members(client, admin, tmp_path):
    project = _project(client, admin)
    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={"code": "asset-outsider", "name": "Outsider", "permissions": ["project.read"]},
    ).json()["data"]
    email = f"asset-outsider-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    created = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Outsider",
            "password": password,
            "role_ids": [role["id"]],
        },
    )
    assert created.status_code == 201, created.text
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    denied = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=headers,
        files={"file": ("frame.png", _png(tmp_path, "deny.png"), "image/png")},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"


def test_project_member_cannot_read_or_mutate_another_projects_asset(client, admin, tmp_path):
    project_a = _project(client, admin)
    project_b = _project(client, admin)
    asset_a = _upload(
        client, admin, project_a["record_id"], _png(tmp_path, "project-a.png")
    ).json()["data"]
    asset_b = _upload(
        client, admin, project_b["record_id"], _png(tmp_path, "project-b.png")
    ).json()["data"]

    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"asset-reader-{uuid.uuid4().hex[:8]}",
            "name": "Project asset reader",
            "permissions": ["project.read", "creation.write"],
        },
    )
    assert role.status_code == 201, role.text
    email = f"asset-member-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    created = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Project A member",
            "password": password,
            "role_ids": [role.json()["data"]["id"]],
        },
    )
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    member_headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    membership = client.post(
        f"/api/v1/projects/{project_a['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": created.json()["data"]["id"], "project_role": "artist"},
    )
    assert membership.status_code == 201, membership.text

    # Membership grants access only to project A, never to project B by guessed UUID.
    allowed = client.get(f"/api/v1/assets/{asset_a['id']}", headers=member_headers)
    assert allowed.status_code == 200, allowed.text

    denied_detail = client.get(f"/api/v1/assets/{asset_b['id']}", headers=member_headers)
    assert denied_detail.status_code == 403
    assert denied_detail.json()["error"]["code"] == "PERMISSION_DENIED"

    denied_download = client.get(f"/api/v1/assets/{asset_b['id']}/download", headers=member_headers)
    assert denied_download.status_code == 403
    assert denied_download.json()["error"]["code"] == "PERMISSION_DENIED"

    denied_version = client.post(
        f"/api/v1/assets/{asset_b['id']}/versions",
        headers=member_headers,
        files={"file": ("cross-project.png", _png(tmp_path, "cross-project.png"), "image/png")},
    )
    assert denied_version.status_code == 403
    assert denied_version.json()["error"]["code"] == "PERMISSION_DENIED"


def test_export_cannot_reference_another_projects_assets(client, admin, tmp_path):
    project_a = _project(client, admin)
    project_b = _project(client, admin)
    foreign_asset = _upload(
        client, admin, project_b["record_id"], _png(tmp_path, "foreign-export.png")
    ).json()["data"]

    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"export-member-{uuid.uuid4().hex[:8]}",
            "name": "Export member",
            "permissions": ["project.read", "creation.write"],
        },
    ).json()["data"]
    email = f"export-member-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    user = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Project A exporter",
            "password": password,
            "role_ids": [role["id"]],
        },
    ).json()["data"]
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]["access_token"]
    member_headers = {"Authorization": f"Bearer {token}"}
    membership = client.post(
        f"/api/v1/projects/{project_a['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": user["id"], "project_role": "artist"},
    )
    assert membership.status_code == 201, membership.text

    response = client.post(
        f"/api/v1/projects/{project_a['record_id']}/exports",
        headers=member_headers,
        json={"asset_ids": [foreign_asset["id"]], "width": 320, "height": 240},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


def test_asset_can_be_scoped_to_an_episode_and_filtered(client, admin, tmp_path):
    project = _project(client, admin)
    scoped = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("ep2.png", _png(tmp_path, "ep2.png"), "image/png")},
        data={"title": "第 2 集成片", "episode_number": "2"},
    )
    assert scoped.status_code == 201, scoped.text
    assert scoped.json()["data"]["episode_number"] == 2

    loose = _upload(client, admin, project["record_id"], _png(tmp_path, "loose.png"))
    assert loose.status_code == 201, loose.text
    assert loose.json()["data"]["episode_number"] is None

    filtered = client.get(
        f"/api/v1/projects/{project['record_id']}/assets?episode_number=2",
        headers=admin["headers"],
    )
    assert filtered.status_code == 200, filtered.text
    rows = filtered.json()["data"]
    assert [row["id"] for row in rows] == [scoped.json()["data"]["id"]]

    invalid = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("bad.png", _png(tmp_path, "bad.png"), "image/png")},
        data={"title": "集号非法", "episode_number": "0"},
    )
    assert invalid.status_code == 422, invalid.text


def test_upload_assigns_readable_business_code(client, admin, tmp_path):
    project = _project(client, admin)
    first = _upload(client, admin, project["record_id"], _png(tmp_path, "c1.png")).json()["data"]
    second = _upload(client, admin, project["record_id"], _png(tmp_path, "c2.png")).json()["data"]

    assert first["code"].startswith("素材-")
    assert len(first["code"]) == len("素材-000000")
    assert first["code"].replace("素材-", "").isdigit()
    assert second["code"] != first["code"]
    # 编号随入库单调递增，便于与线下台账对号
    assert int(second["code"].split("-")[1]) > int(first["code"].split("-")[1])

    listing = client.get(
        f"/api/v1/projects/{project['record_id']}/assets", headers=admin["headers"]
    ).json()["data"]
    assert {row["code"] for row in listing} == {first["code"], second["code"]}


def test_reference_projection_carries_project_and_object_labels(client, admin, tmp_path):
    project = _project(client, admin)
    first = _upload(client, admin, project["record_id"], _png(tmp_path, "r1.png")).json()["data"]
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/exports",
        headers=admin["headers"],
        json={"asset_ids": [first["id"]], "width": 320, "height": 240, "seconds_per_image": 1.0},
    )
    assert response.status_code == 201, response.text
    video = response.json()["data"]["asset"]

    refs = client.get(f"/api/v1/assets/{video['id']}/references", headers=admin["headers"])
    assert refs.status_code == 200, refs.text
    body = refs.json()["data"]
    assert body["asset_code"] == video["code"]
    item = body["items"][0]
    assert item["ref_type"] == "export_job"
    assert item["ref_type_label"] == "导出任务"
    assert item["object_label"] == "导出任务 · 已完成"
    assert item["reference_status"] == "有效"
    # 项目在页面上的编号即项目列表返回的 id
    assert item["project_code"] == project["id"]
    assert item["project_name"] == "Asset Pilot"

    detail = client.get(f"/api/v1/assets/{video['id']}", headers=admin["headers"]).json()["data"]
    assert detail["references"][0]["object_label"] == "导出任务 · 已完成"


def test_asset_catalog_publishes_category_dictionary(client, admin):
    response = client.get("/api/v1/assets/catalog", headers=admin["headers"])
    assert response.status_code == 200, response.text
    catalog = response.json()["data"]
    kinds = {item["value"]: item["label"] for item in catalog["kinds"]}
    assert kinds["image"] == "图片资产"
    assert kinds["video"] == "成片与交付资产"
    assert {item["value"] for item in catalog["qc_statuses"]} == {"pending", "passed", "failed"}
    statuses = {item["value"]: item["label"] for item in catalog["statuses"]}
    assert statuses["formal"] == "正式"
