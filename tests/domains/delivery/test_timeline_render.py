"""时间线渲染成片：冻结版才允许出片，出片必须是能被播放器打开的 MP4。

这条链路补的是原先的空档——导出只按图片顺序拼幻灯片，时间线只管编排不产出成片。
用例用真实 ffmpeg 生成的两段素材走完整条路：登记素材、铺轨、冻结、渲染、复核。
"""

import hashlib
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.domains.assets import service as assets_service
from app.domains.assets.models import MediaAsset
from app.domains.projects.models import Project
from app.infrastructure import media, storage

FFMPEG = shutil.which("ffmpeg")


@pytest.fixture()
def ffmpeg_binary():
    if FFMPEG is None:
        pytest.skip("ffmpeg is not installed in this environment")
    return FFMPEG


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"render-{uuid.uuid4().hex[:6]}", "name": "渲染验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _post_state(db_session, record_id: str) -> Project:
    project = db_session.get(Project, uuid.UUID(record_id))
    project.status = "后期制作中"
    db_session.commit()
    return project


def _make_clip(
    ffmpeg: str, project_id: str, name: str, seconds: float, *, audio: bool
) -> tuple[Path, str]:
    """在存储目录里造一段真实视频；带音频的用来验证原声保留。"""
    key = storage.build_key(uuid.UUID(project_id), name)
    path = storage.resolve(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25"]
    if audio:
        command += ["-f", "lavfi", "-i", "sine=frequency=440"]
    command += ["-t", f"{seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        command += ["-c:a", "aac"]
    command.append(str(path))
    subprocess.run(command, check=True, capture_output=True)  # noqa: S603
    return path, key


def _register(db_session, project: Project, path: Path, key: str, *, label: str):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return assets_service.ensure_generated_asset(
        db_session,
        project=project,
        storage_key=key,
        mime_type="video/mp4",
        size_bytes=path.stat().st_size,
        checksum=digest,
        label=label,
        actor_user_id=None,
        episode_number=1,
    )


def _ready_clip(
    ffmpeg: str,
    db_session,
    project: dict,
    name: str,
    *,
    seconds: float = 1.0,
    audio: bool = False,
) -> str:
    row = _post_state(db_session, project["record_id"])
    path, key = _make_clip(ffmpeg, project["record_id"], name, seconds, audio=audio)
    return _register(db_session, row, path, key, label=name).code


def _timeline(client, admin, project_id: str, codes: list[str]) -> dict:
    tracks = [
        {
            "kind": "video",
            "name": "视频轨",
            "items": [
                {
                    "id": f"V{index}",
                    "label": f"镜头{index}",
                    "shot": index,
                    "asset": code,
                    "selected": True,
                    "start": (index - 1) * 1500,
                    "end": index * 1500,
                }
                for index, code in enumerate(codes, start=1)
            ],
        },
        {
            "kind": "subtitle",
            "name": "字幕轨",
            "items": [
                {"id": "S1", "text": "雨夜开场", "start": 0, "end": 1400, "label": "字幕"},
            ],
        },
    ]
    response = client.post(
        f"/api/v1/projects/{project_id}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "tracks": tracks,
            "timebase": 25,
            "duration_ms": 1500 * len(codes),
            "note": "渲染验收",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _freeze(client, admin, ref: str) -> dict:
    response = client.post(f"/api/v1/timelines/{ref}/freeze", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _render(client, admin, project_id: str, payload: dict | None = None):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/1/render",
        headers=admin["headers"],
        json=payload or {},
    )


def test_render_produces_a_playable_episode_output(client, admin, db_session, ffmpeg_binary):
    project = _project(client, admin)
    row = _post_state(db_session, project["record_id"])
    first, first_key = _make_clip(
        ffmpeg_binary, project["record_id"], "clip-a.mp4", 1.5, audio=True
    )
    second, second_key = _make_clip(
        ffmpeg_binary, project["record_id"], "clip-b.mp4", 1.5, audio=False
    )
    codes = [
        _register(db_session, row, first, first_key, label="片段甲").code,
        _register(db_session, row, second, second_key, label="片段乙").code,
    ]
    timeline = _timeline(client, admin, project["record_id"], codes)
    _freeze(client, admin, timeline["version"])

    response = _render(
        client,
        admin,
        project["record_id"],
        {"width": 540, "height": 960, "fps": 25, "note": "渲染验收"},
    )
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["render"]["hasAudio"] is True
    assert body["render"]["hasSubtitle"] is True
    assert body["render"]["width"] == 540
    assert body["render"]["height"] == 960
    duration = body["render"]["durationMs"]
    assert duration is not None and 2600 <= duration <= 3600

    outputs = client.get(
        f"/api/v1/projects/{project['record_id']}/episode-outputs", headers=admin["headers"]
    )
    assert outputs.status_code == 200, outputs.text
    assert [item["id"] for item in outputs.json()["data"]] == [body["id"]]

    rendered = db_session.scalar(
        select(MediaAsset).where(MediaAsset.code == body["render"]["asset"])
    )
    assert rendered is not None
    stored = storage.resolve(rendered.storage_key)
    assert stored.is_file(), "rendered file should be stored under the storage root"
    probed = media.probe(stored)
    assert probed["has_video"] is True
    assert probed["has_subtitle"] is True


def test_render_requires_a_frozen_timeline(client, admin, db_session, ffmpeg_binary):
    project = _project(client, admin)
    code = _ready_clip(ffmpeg_binary, db_session, project, "clip-c.mp4")
    _timeline(client, admin, project["record_id"], [code])

    response = _render(client, admin, project["record_id"])
    assert response.status_code in (404, 409), response.text


def test_render_reports_timeline_without_bound_clip(client, admin, db_session):
    """页面新建的时间线可能只有镜号没有素材：必须给出可操作的原因，而不是空轨失败。"""
    project = _project(client, admin)
    _post_state(db_session, project["record_id"])
    created = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "tracks": [
                {
                    "kind": "video",
                    "name": "视频轨",
                    "items": [{"id": "V1", "label": "镜头1", "start": 0, "end": 1000}],
                }
            ],
            "timebase": 25,
            "duration_ms": 1000,
            "note": "未绑素材",
        },
    )
    assert created.status_code == 201, created.text
    _freeze(client, admin, created.json()["data"]["version"])

    response = _render(client, admin, project["record_id"])
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "TIMELINE_NO_CLIP"


def test_render_reports_missing_clip_file(client, admin, db_session, ffmpeg_binary):
    project = _project(client, admin)
    row = _post_state(db_session, project["record_id"])
    path, key = _make_clip(ffmpeg_binary, project["record_id"], "clip-d.mp4", 1.0, audio=False)
    code = _register(db_session, row, path, key, label="片段丁").code
    timeline = _timeline(client, admin, project["record_id"], [code])
    _freeze(client, admin, timeline["version"])
    path.unlink()

    response = _render(client, admin, project["record_id"])
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "ASSET_FILE_MISSING"


def test_rendering_the_same_frozen_version_twice_conflicts(
    client, admin, db_session, ffmpeg_binary
):
    project = _project(client, admin)
    code = _ready_clip(ffmpeg_binary, db_session, project, "clip-e.mp4")
    timeline = _timeline(client, admin, project["record_id"], [code])
    _freeze(client, admin, timeline["version"])

    first = _render(client, admin, project["record_id"])
    assert first.status_code == 201, first.text
    second = _render(client, admin, project["record_id"])
    assert second.status_code == 409, second.text
    assert second.json()["error"]["code"] == "OUTPUT_ALREADY_EXISTS"
