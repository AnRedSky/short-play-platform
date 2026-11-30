"""真实供应商链路：把「派发 → 尝试 → 产物落库 → 候选选中」跑在真网关上。

默认跳过；设置 ``LOCALAI_BASE_URL``（例如 http://127.0.0.1:11435/v1）与
``LOCALAI_API_KEY`` 后执行，用例会真实登记供应商、验证连通性、登记模型档案、
配置能力路由，然后派发一条最小生成任务并核对落盘字节与候选选中。

本机网关属于私有网段，跑之前必须打开 ``PROVIDER_ALLOW_PRIVATE_NETWORKS=true``。
"""

import os
import time
import uuid
from pathlib import Path

import pytest

from app.domains.creation.models import Episode, Shot, Storyboard
from app.infrastructure import storage
from app.utils.datetime import utcnow

BASE_URL = os.environ.get("LOCALAI_BASE_URL", "").rstrip("/")
API_KEY = os.environ.get("LOCALAI_API_KEY", "")
IMAGE_MODEL = os.environ.get("LOCALAI_IMAGE_MODEL", "sd-1.5-ggml")

pytestmark = pytest.mark.skipif(
    not BASE_URL or not API_KEY, reason="需要 LOCALAI_BASE_URL 与 LOCALAI_API_KEY"
)


def _provider(client, admin) -> dict:
    response = client.post(
        "/api/v1/providers",
        headers=admin["headers"],
        json={
            "code": f"localai-{uuid.uuid4().hex[:4]}",
            "name": "本地推理网关",
            "adapter": "openai_compatible",
            "base_url": BASE_URL,
            "auth_type": "bearer",
            "api_key": API_KEY,
            "capabilities": ["text_generation", "image_generation", "tts"],
            "region": "本地",
            "timeout_seconds": 240,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_real_provider_runs_dispatch_to_selected_candidate(client, admin, db_session):
    provider = _provider(client, admin)
    probe = client.post(
        f"/api/v1/providers/{provider['code']}/test", headers=admin["headers"]
    )
    assert probe.status_code == 200, probe.text
    assert probe.json()["data"]["healthy"] is True, probe.text

    profile = client.post(
        "/api/v1/model-profiles",
        headers=admin["headers"],
        json={
            "provider": provider["code"],
            "model": IMAGE_MODEL,
            "cap": "image_generation",
            "io_spec": "文本 → 512×512 PNG",
            "limits": "单次 1 张，≤512×512",
            "price_note": "本地算力自付",
            "license": "本地部署，模型许可遵循上游",
            "status": "启用",
            "note": "真实网关上的图像能力，用于验证产物入库",
        },
    )
    assert profile.status_code == 201, profile.text
    profile_row = profile.json()["data"]

    route = client.post(
        "/api/v1/capabilities/image_generation/route",
        headers=admin["headers"],
        json={
            "primary_id": profile_row["id"],
            "fallback": "无",
            "reason": "本地网关验收",
        },
    )
    assert route.status_code == 200, route.text

    project = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"real-{uuid.uuid4().hex[:6]}", "name": "真实链路"},
    ).json()["data"]
    episode = Episode(
        project_id=uuid.UUID(project["record_id"]), episode_number=1, title="第一集"
    )
    db_session.add(episode)
    db_session.flush()
    storyboard = Storyboard(
        episode_id=episode.id, version_number=1, status="已固化", locked_at=utcnow()
    )
    db_session.add(storyboard)
    db_session.flush()
    shot = Shot(storyboard_id=storyboard.id, shot_number=1, description="雨夜推镜")
    db_session.add(shot)
    db_session.commit()

    created = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={
            "capability": "image_generation",
            "prompt": "cinematic rain night street, 35mm",
            "shot_id": str(shot.id),
            "parameters": {"width": 512, "height": 512},
        },
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["data"]["id"]

    detail: dict = {}
    for _ in range(4):
        dispatched = client.post(
            "/api/v1/generation/queue/dispatch?limit=5", headers=admin["headers"]
        )
        assert dispatched.status_code == 200, dispatched.text
        detail = client.get(
            f"/api/v1/generation/tasks/{task_id}", headers=admin["headers"]
        ).json()["data"]
        if detail["status"] in ("succeeded", "failed"):
            break
        time.sleep(10)
    assert detail["status"] == "succeeded", detail
    output = detail["result_payload"]
    assert output["storage_key"].endswith(".png"), output
    assert output["size_bytes"] > 0, output
    assert storage.exists(output["storage_key"]) is True

    candidates = client.get(
        f"/api/v1/shots/{shot.id}/candidates", headers=admin["headers"]
    ).json()["data"]
    assert len(candidates) == 1
    assert candidates[0]["selectable"] is True
    assert candidates[0]["selected"] is False

    selected = client.post(
        f"/api/v1/shots/{shot.id}/candidates/{task_id}/select",
        headers=admin["headers"],
    )
    assert selected.status_code == 200, selected.text
    assert selected.json()["data"]["selected"] is True

    # 视频能力目前没有可用端点：必须给出「去补配置」的明确回执，而不是静默假成功。
    video = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={
            "capability": "video_generation",
            "prompt": "雨夜推镜",
            "shot_id": str(shot.id),
        },
    )
    assert video.status_code == 201, video.text
    video_id = video.json()["data"]["id"]
    client.post("/api/v1/generation/queue/dispatch?limit=5", headers=admin["headers"])
    video_detail = client.get(
        f"/api/v1/generation/tasks/{video_id}", headers=admin["headers"]
    ).json()["data"]
    assert video_detail["status"] == "failed", video_detail
    assert video_detail["error_code"] in (
        "PROVIDER_NOT_CONFIGURED",
        "MODEL_NOT_ROUTABLE",
        "MODEL_NOT_REGISTERED",
    ), video_detail
    assert Path(output["storage_key"]).name
