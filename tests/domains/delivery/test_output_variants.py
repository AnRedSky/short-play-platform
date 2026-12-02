"""成片多规格输出：一条时间线出主片、适配档与预览档，档位随项目画幅变化。

用例走真实渲染链路（真实 ffmpeg 素材），核对三件事：档位矩阵按项目画幅选择、
每档都有可播放文件与素材台账、指定档位时主片仍由时间线直出。
"""

import hashlib
import shutil
import subprocess
import uuid

import pytest

from app.domains.assets import service as assets_service
from app.domains.delivery.constants import profiles_for_project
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
        json={"code": f"variant-{uuid.uuid4().hex[:6]}", "name": "多规格验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _enter_post(db_session, project: dict, *, ratio: str) -> Project:
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.ratio = ratio
    row.status = "后期制作中"
    db_session.commit()
    return row


def _clip(ffmpeg: str, db_session, row: Project, name: str) -> str:
    key = storage.build_key(row.id, name)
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
            "1.0",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    asset = assets_service.ensure_generated_asset(
        db_session,
        project=row,
        storage_key=key,
        mime_type="video/mp4",
        size_bytes=path.stat().st_size,
        checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
        label="多规格片段",
        actor_user_id=None,
        episode_number=1,
    )
    return asset.code


def _frozen_timeline(client, admin, project_id: str, asset_code: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/timelines",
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
                            "asset": asset_code,
                            "selected": True,
                            "start": 0,
                            "end": 1000,
                        }
                    ],
                }
            ],
            "timebase": 25,
            "duration_ms": 1000,
            "note": "多规格验收",
        },
    )
    assert response.status_code == 201, response.text
    timeline = response.json()["data"]
    frozen = client.post(
        f"/api/v1/timelines/{timeline['version']}/freeze", headers=admin["headers"]
    )
    assert frozen.status_code == 200, frozen.text
    return frozen.json()["data"]


def _prepare(client, admin, db_session, ffmpeg_binary, *, ratio: str) -> dict:
    project = _project(client, admin)
    row = _enter_post(db_session, project, ratio=ratio)
    code = _clip(ffmpeg_binary, db_session, row, f"variant-{uuid.uuid4().hex[:6]}.mp4")
    _frozen_timeline(client, admin, project["record_id"], code)
    return project


def _render(client, admin, project_id: str, payload: dict | None = None):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/1/render",
        headers=admin["headers"],
        json=payload or {},
    )


def test_vertical_project_renders_three_profiles(client, admin, db_session, ffmpeg_binary):
    project = _prepare(client, admin, db_session, ffmpeg_binary, ratio="9:16")
    response = _render(
        client, admin, project["record_id"], {"width": 240, "height": 426, "fps": 25}
    )
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    expected = [item["code"] for item in profiles_for_project("9:16")]
    assert expected == ["master_vertical", "horizontal_1080", "preview_vertical"]
    assert [item["profile_code"] for item in body["variants"]] == expected
    assert [item["profile_code"] for item in body["render"]["variants"]] == expected

    master = body["variants"][0]
    assert master["role"] == "master"
    assert (master["width"], master["height"]) == (240, 426)

    for item in body["variants"]:
        path = storage.resolve(item["storage_key"])
        assert path.is_file(), f"{item['profile_code']} 应当落盘"
        assert path.stat().st_size > 0
        assert item["size_bytes"] == path.stat().st_size
        probed = media.probe(path)
        assert probed["has_video"] is True
        assert (probed["width"], probed["height"]) == (item["width"], item["height"])

    preview = next(item for item in body["variants"] if item["profile_code"] == "preview_vertical")
    assert (preview["width"], preview["height"]) == (540, 960)


def test_horizontal_project_uses_horizontal_matrix(client, admin, db_session, ffmpeg_binary):
    project = _prepare(client, admin, db_session, ffmpeg_binary, ratio="16:9")
    response = _render(
        client, admin, project["record_id"], {"width": 426, "height": 240, "fps": 25}
    )
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert [item["profile_code"] for item in body["variants"]] == [
        "master_horizontal",
        "vertical_720",
        "preview_horizontal",
    ]
    master = body["variants"][0]
    assert master["role"] == "master"
    assert (master["width"], master["height"]) == (426, 240)


def test_explicit_profile_codes_keep_master_first(client, admin, db_session, ffmpeg_binary):
    project = _prepare(client, admin, db_session, ffmpeg_binary, ratio="9:16")
    response = _render(
        client,
        admin,
        project["record_id"],
        {"width": 240, "height": 426, "profile_codes": ["preview_vertical"]},
    )
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert [item["profile_code"] for item in body["variants"]] == [
        "master_vertical",
        "preview_vertical",
    ]


def test_unknown_profile_code_is_rejected(client, admin, db_session, ffmpeg_binary):
    project = _prepare(client, admin, db_session, ffmpeg_binary, ratio="9:16")
    response = _render(client, admin, project["record_id"], {"profile_codes": ["ultra_8k"]})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
