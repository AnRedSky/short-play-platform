"""SUP-08：签名下载、存储巡检与生命周期回收。"""

import uuid
from datetime import timedelta

from app.domains.assets.models import AssetUploadSession
from app.infrastructure import storage
from app.utils.datetime import utcnow


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"st-{uuid.uuid4().hex[:6]}", "title": "Storage"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _asset(client, admin, project_id) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": ("frame.png", b"\x89PNG\r\n\x1a\nbody", "image/png")},
        data={"title": "frame"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_signed_url_gives_access_without_a_bearer_token(client, admin):
    project = _project(client, admin)
    asset = _asset(client, admin, project["record_id"])

    signed = client.get(
        f"/api/v1/assets/{asset['id']}/signed-url", headers=admin["headers"]
    )
    assert signed.status_code == 200, signed.text
    payload = signed.json()["data"]
    assert payload["expires_in"] > 0

    anonymous = client.get(payload["url"])
    assert anonymous.status_code == 200, anonymous.text
    assert anonymous.content == b"\x89PNG\r\n\x1a\nbody"


def test_tampered_signature_is_rejected(client, admin):
    project = _project(client, admin)
    asset = _asset(client, admin, project["record_id"])
    payload = client.get(
        f"/api/v1/assets/{asset['id']}/signed-url", headers=admin["headers"]
    ).json()["data"]

    broken = payload["url"].replace("signature=", "signature=0")
    response = client.get(broken)
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "STORAGE_SIGNATURE_INVALID"


def test_expired_signature_is_rejected(client, admin):
    project = _project(client, admin)
    asset = _asset(client, admin, project["record_id"])
    key = asset["storage_key"]
    expires_at = int(utcnow().timestamp()) - 5
    signature = storage.sign_download(key, expires_at=expires_at)
    response = client.get(
        f"/api/v1/media?key={key}&expires={expires_at}&signature={signature}"
    )
    assert response.status_code == 403, response.text
    assert not storage.verify_download(key, expires_at=expires_at, signature=signature)


def test_storage_overview_reports_usage_and_session_distribution(client, admin):
    project = _project(client, admin)
    _asset(client, admin, project["record_id"])
    response = client.get("/api/v1/ops/storage/usage", headers=admin["headers"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["asset_bytes"] > 0
    assert data["max_upload_size"] > 0
    usage = client.get(
        f"/api/v1/projects/{project['record_id']}/storage-usage", headers=admin["headers"]
    )
    assert usage.status_code == 200, usage.text
    assert usage.json()["data"]["occupied_bytes"] > 0


def test_cleanup_expires_stale_sessions_and_is_idempotent(client, admin, db_session):
    project = _project(client, admin)
    storage_key = f"asset-uploads/{project['record_id']}/2026/12/stale.bin"
    storage.write_bytes(storage_key, b"stale-bytes")
    session = AssetUploadSession(
        project_id=uuid.UUID(project["record_id"]),
        token_hash="x" * 64,
        storage_key=storage_key,
        filename="stale.png",
        mime_type="image/png",
        max_bytes=1024,
        status="uploaded",
        size_bytes=len(b"stale-bytes"),
        expires_at=utcnow() - timedelta(hours=2),
    )
    db_session.add(session)
    db_session.flush()
    db_session.commit()

    first = client.post("/api/v1/ops/storage/cleanup", headers=admin["headers"])
    assert first.status_code == 200, first.text
    assert first.json()["data"]["expired_sessions"] >= 1
    db_session.expire_all()
    assert not storage.exists(storage_key)

    second = client.post("/api/v1/ops/storage/cleanup", headers=admin["headers"])
    assert second.status_code == 200, second.text
    assert second.json()["data"]["expired_sessions"] == 0

    logs = client.get(
        "/api/v1/audit-logs",
        headers=admin["headers"],
        params={"action": "storage.upload_session.expire"},
    )
    assert logs.status_code == 200, logs.text
    assert logs.json()["data"], "过期回收必须留痕"
