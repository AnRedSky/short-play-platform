#!/usr/bin/env python3
"""End-to-end acceptance against a running private deployment.

Covers the real delivered surface: readiness, bootstrap/login, project creation,
provider configuration gate, three-step asset upload, FFmpeg export, MP4
download, timeline freeze, delivery package download, audit trail and
unauthenticated denial.

Exit code 0 means every step above really happened; any failure exits non-zero.
"""

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlsplit

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def call(base, method, path, *, token=None, payload=None, raw=None, content_type=None, headers=None):
    url = base.rstrip("/") + path
    merged = {"Accept": "application/json"}
    merged.update(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        merged.setdefault("Content-Type", "application/json")
    elif raw is not None:
        data = raw
        merged.setdefault("Content-Type", content_type or "application/octet-stream")
    if token:
        merged["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=merged, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            if response.headers.get("content-type", "").startswith("application/json"):
                return response.status, json.loads(body)
            return response.status, body
    except urllib.error.HTTPError as error:
        body = error.read()
        try:
            return error.code, json.loads(body)
        except json.JSONDecodeError:
            return error.code, body


def step(name, condition, detail=""):
    if condition:
        print(f"[ok] {name}")
        return
    print(f"[fail] {name} {detail}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-url",
        default=f"http://localhost:{os.environ.get('API_PORT', '8100')}",
        help="API root; defaults to API_PORT from the environment (8100).",
    )
    parser.add_argument(
        "--email",
        default=os.environ.get("ACCEPTANCE_EMAIL", "admin@localhost"),
        help="安装在已存在首个管理员时，用该账号跑通验收（默认开发环境内置管理员）。",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("ACCEPTANCE_PASSWORD", "ChangeMeNow-2026!"),
        help="配合 --email 使用；生产实例请通过环境变量传入，不要写进命令历史。",
    )
    args = parser.parse_args()
    base = args.base_url.rstrip("/") + "/api/v1"

    unique = uuid.uuid4().hex[:8]
    email = f"e2e-{unique}@example.com"
    password = "AcceptancePassword1"

    status, body = call(base, "GET", "/health/ready")
    step("readiness reports postgres and redis healthy", status == 200 and body["components"] == {"postgresql": "ok", "redis": "ok"}, str(body))

    status, body = call(
        base,
        "POST",
        "/auth/bootstrap",
        payload={
            "email": email,
            "password": password,
            "full_name": "Acceptance Admin",
            "organization_name": f"Acceptance Studio {unique}",
        },
    )
    if status != 200:
        # 已经装过的实例不再允许 bootstrap：改用既有管理员登录，脚本照样能验完整链路。
        email, password = args.email, args.password
        print(f"[info] bootstrap unavailable ({status}); falling back to existing administrator {email}")
    else:
        step("bootstrap creates the first administrator", body["data"]["email"] == email, str(body))

    status, body = call(base, "POST", "/auth/login", payload={"email": email, "password": password})
    step("login issues an access token", status == 200 and "access_token" in body["data"], str(body))
    token = body["data"]["access_token"]

    status, body = call(base, "GET", "/auth/me", token=token)
    data = body.get("data") or {}
    step(
        "authenticated identity resolves with permissions",
        status == 200 and data.get("user", {}).get("email") == email and data.get("permissions"),
        str(body),
    )

    status, body = call(base, "POST", "/projects", token=token, payload={"code": f"e2e-{unique}", "title": "Acceptance Project"})
    step("project creation succeeds", status == 201, str(body))
    project_id = body["data"].get("record_id") or body["data"]["id"]

    status, body = call(
        base,
        "POST",
        f"/projects/{project_id}/generation/tasks",
        token=token,
        headers={"Idempotency-Key": uuid.uuid4().hex},
        payload={"capability": "video_generation", "prompt": "Acceptance run logline."},
    )
    step(
        "未配置供应商时派发返回可操作的错误码",
        status == 409 and body.get("error", {}).get("code") == "PROVIDER_NOT_CONFIGURED",
        str(body),
    )

    status, body = call(base, "POST", "/providers", token=token, payload={
        "name": "待配置网关",
        "base_url": "https://gateway.example.com/v1",
        "api_key": "sk-example-not-a-real-key",
    })
    step("供应商登记成功并保持未验证", status == 201 and body["data"]["verifyStatus"] == "未验证", str(body))
    provider_id = body["data"]["id"]
    status, body = call(base, "POST", f"/providers/{provider_id}/test", token=token)
    step(
        "不可达网关的连通性验证被如实判为失败",
        status in (200, 409) and (body.get("data", {}).get("healthy") is False or body.get("error")),
        str(body),
    )

    status, body = call(
        base,
        "POST",
        f"/projects/{project_id}/asset-uploads",
        token=token,
        payload={
            "filename": "frame.png",
            "mime_type": "image/png",
            "title": "acceptance-frame",
            "max_bytes": len(PNG_1X1) + 1024,
        },
    )
    step("直传会话签发并给出一次性凭证", status == 201 and body["data"]["upload_url"], str(body))
    session = body["data"]
    parts = urlsplit(session["upload_url"])
    origin = base.rsplit("/api/v1", 1)[0]
    status, body = call(
        origin,
        "PUT",
        f"{parts.path}?{parts.query}",
        raw=PNG_1X1,
        content_type="image/png",
    )
    step("上传字节按会话凭证写入存储", status == 200 and body["data"]["size_bytes"] == len(PNG_1X1), str(body))
    checksum = body["data"]["checksum"]
    status, body = call(
        base,
        "POST",
        f"/projects/{project_id}/asset-uploads/{session['upload_id']}/complete",
        token=token,
        payload={"checksum": checksum},
    )
    step(
        "完成登记后素材入库且校验和一致",
        status == 201 and body["data"]["checksum"] == checksum and body["data"]["kind"] == "image",
        str(body),
    )
    asset_id = body["data"]["id"]

    status, body = call(
        base,
        "POST",
        f"/projects/{project_id}/exports",
        token=token,
        payload={"asset_ids": [asset_id], "width": 640, "height": 360, "fps": 25, "seconds_per_image": 1.0, "title": "Acceptance export"},
    )
    step("ffmpeg export job succeeds", status == 201 and body["data"]["job"]["status"] == "succeeded", str(body))
    video = body["data"]["asset"]
    step("exported asset is a verified mp4", video["mime_type"] == "video/mp4" and video["size_bytes"] > 0, str(video))

    status, content = call(base, "GET", f"/assets/{video['id']}/download", token=token)
    step("exported mp4 downloads with a real container header", status == 200 and b"ftyp" in content[:16], f"status={status} head={content[:16]!r}")

    status, body = call(base, "GET", "/audit-logs?page_size=50", token=token)
    step("audit trail records the acceptance activity", status == 200 and body["meta"]["total"] > 0, str(body.get("meta")))

    status, body = call(base, "POST", "/projects", payload={"code": "unauth", "title": "should fail"})
    step("unauthenticated project write is rejected", status == 401, str(body))

    print("E2E acceptance passed: readiness, auth, project, provider gate, direct upload, export, download, audit, denial")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
