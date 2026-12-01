"""AST-04：上传白名单、单文件上限与项目配额。"""

import uuid
from types import SimpleNamespace

import pytest

from app.domains.assets import upload_policy
from app.public.constants import ErrorCode
from app.public.exceptions import AppError


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"up-{uuid.uuid4().hex[:6]}", "title": "Upload Policy"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_policy_endpoint_returns_the_enforced_rules(client, admin):
    response = client.get("/api/v1/assets/upload-policy", headers=admin["headers"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert ".png" in data["allowedExtensions"]
    assert ".exe" not in data["allowedExtensions"]
    assert data["maxBytes"] > 0
    assert data["typeErrorHint"].startswith("允许的类型：")
    kinds = {item["kind"] for item in data["allowedTypes"]}
    assert {"image", "video", "audio", "document"} <= kinds


def test_non_whitelisted_extension_is_rejected_with_allowed_list(client, admin):
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("payload.exe", b"MZ-binary", "application/octet-stream")},
        data={"title": "binary"},
    )
    assert response.status_code == 415, response.text
    error = response.json()["error"]
    assert error["code"] == ErrorCode.UPLOAD_TYPE_NOT_ALLOWED
    assert ".exe" not in error["details"]["allowed_extensions"]
    assert ".png" in error["details"]["allowed_mime_types"] or "image/png" in error["details"][
        "allowed_mime_types"
    ]


def test_extension_and_mime_must_both_match(client, admin):
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("disguised.png", b"plain text", "text/plain")},
        data={"title": "disguised"},
    )
    assert response.status_code == 415, response.text
    assert response.json()["error"]["code"] == ErrorCode.UPLOAD_TYPE_NOT_ALLOWED


def test_generic_mime_type_is_normalised_from_extension(client, admin):
    project = _project(client, admin)
    # 浏览器只报 octet-stream 时按扩展名判定，并把落库类型归一为白名单首项。
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("note.txt", b"hello", "application/octet-stream")},
        data={"title": "note"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["data"]["mime_type"] == "text/plain"


def test_direct_upload_rejects_bad_type_before_content_is_sent(client, admin):
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/asset-uploads",
        headers=admin["headers"],
        json={"filename": "virus.exe", "mime_type": "application/octet-stream"},
    )
    assert response.status_code == 415, response.text
    assert response.json()["error"]["code"] == ErrorCode.UPLOAD_TYPE_NOT_ALLOWED


def test_size_and_quota_are_two_distinct_rejections(monkeypatch):
    fake = SimpleNamespace(max_upload_size=10, project_storage_quota_bytes=100)
    monkeypatch.setattr(upload_policy, "get_settings", lambda: fake)

    with pytest.raises(AppError) as size_error:
        upload_policy.assert_within_limits(11, occupied_bytes=0, filename="a.png")
    assert size_error.value.code == ErrorCode.PAYLOAD_TOO_LARGE
    assert size_error.value.status_code == 413

    with pytest.raises(AppError) as quota_error:
        upload_policy.assert_within_limits(10, occupied_bytes=95, filename="a.png")
    assert quota_error.value.code == ErrorCode.STORAGE_QUOTA_EXCEEDED
    assert quota_error.value.details["remaining_bytes"] == 5

    upload_policy.assert_within_limits(5, occupied_bytes=95, filename="a.png")


def test_quota_exceeded_returns_413_through_the_api(client, admin, monkeypatch):
    project = _project(client, admin)
    fake = SimpleNamespace(
        max_upload_size=1024 * 1024,
        project_storage_quota_bytes=1,
        storage_signed_url_ttl_seconds=60,
    )
    monkeypatch.setattr(upload_policy, "get_settings", lambda: fake)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("tiny.png", b"\x89PNG\r\n\x1a\n", "image/png")},
        data={"title": "tiny"},
    )
    assert response.status_code == 413, response.text
    assert response.json()["error"]["code"] == ErrorCode.STORAGE_QUOTA_EXCEEDED


def test_empty_file_is_a_validation_error(client, admin):
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=admin["headers"],
        files={"file": ("empty.png", b"", "image/png")},
        data={"title": "empty"},
    )
    assert response.status_code in (400, 422), response.text
