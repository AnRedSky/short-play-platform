"""S1 联调链路：账号 → 权限 → 立项 → 上传 → 签名下载 → 巡检回收 → 派发口径。

一条用例串起本阶段的七项交付，任何一环回退都会在这里失败：
白名单只在前端生效、签名链接不需要登录态、巡检不可重复执行、派发回落演示模型，
这些退化都会让本用例挂掉，而不只是让某个单元断言失败。
"""

import uuid
from datetime import timedelta

from app.domains.assets.models import AssetUploadSession
from app.domains.workflow.constants import DEFAULT_TEMPLATE
from app.infrastructure import storage
from app.utils.datetime import utcnow


def test_s1_end_to_end_chain(client, admin, db_session):
    # 1. 上传口径：前端与后端取同一份白名单
    policy = client.get("/api/v1/assets/upload-policy", headers=admin["headers"])
    assert policy.status_code == 200
    allowed = policy.json()["data"]["allowedExtensions"]
    assert ".png" in allowed and ".exe" not in allowed

    project = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"s1-{uuid.uuid4().hex[:6]}", "title": "S1 联调"},
    ).json()["data"]
    project_id = project["record_id"]

    # 2. 白名单拦截：服务端先拒，不落盘
    rejected = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": ("run.exe", b"MZ", "application/octet-stream")},
        data={"title": "bad"},
    )
    assert rejected.status_code == 415
    assert rejected.json()["error"]["code"] == "UPLOAD_TYPE_NOT_ALLOWED"

    # 3. 正常上传 + 项目占用统计
    asset = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": ("cover.png", b"\x89PNG\r\n\x1a\nchain", "image/png")},
        data={"title": "封面"},
    ).json()["data"]
    usage = client.get(
        f"/api/v1/projects/{project_id}/storage-usage", headers=admin["headers"]
    ).json()["data"]
    assert usage["occupied_bytes"] >= asset["size_bytes"]

    # 4. 签名下载：无登录态可取，篡改签名即失败
    signed = client.get(
        f"/api/v1/assets/{asset['id']}/signed-url", headers=admin["headers"]
    ).json()["data"]
    assert client.get(signed["url"]).status_code == 200
    assert client.get(signed["url"].replace("signature=", "signature=0")).status_code == 403

    # 5. 巡检：过期会话被回收，重复执行不再有可回收对象
    key = f"asset-uploads/{project_id}/2026/12/stale.bin"
    storage.write_bytes(key, b"stale")
    db_session.add(
        AssetUploadSession(
            project_id=uuid.UUID(project_id),
            token_hash="y" * 64,
            storage_key=key,
            filename="stale.png",
            mime_type="image/png",
            max_bytes=64,
            status="uploaded",
            size_bytes=5,
            expires_at=utcnow() - timedelta(hours=1),
        )
    )
    db_session.commit()
    first = client.post("/api/v1/ops/storage/cleanup", headers=admin["headers"]).json()["data"]
    assert first["expired_sessions"] >= 1
    second = client.post("/api/v1/ops/storage/cleanup", headers=admin["headers"]).json()["data"]
    assert second["expired_sessions"] == 0

    # 6. 派发口径：模板不含演示模型；未集成能力提交即拒
    for node in DEFAULT_TEMPLATE["nodes"]:
        assert "model_code" not in node["payload"]
        assert "provider_code" not in node["payload"]
    refused = client.post(
        f"/api/v1/projects/{project_id}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "asr", "prompt": "x", "model_code": "", "provider_code": ""},
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["details"]["degrade_policy"] == "forbidden"
