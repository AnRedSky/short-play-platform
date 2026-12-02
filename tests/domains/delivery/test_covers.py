"""封面与宣传素材：从最新成片抽帧出竖版、横版与方图，登记素材并随交付包附带。

用例用真实 ffmpeg 造一段成片，走接口生成三档封面并核对图像事实（尺寸、体积、
可解码），再验证已生成的档位重复请求时复用而不是重出，以及交付包确实带上封面。
"""

import hashlib
import shutil
import subprocess
import uuid

import pytest

from app.domains.assets import service as assets_service
from app.domains.delivery import covers as covers_service
from app.domains.delivery.constants import COVER_LAYOUTS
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
        json={"code": f"cover-{uuid.uuid4().hex[:6]}", "title": "封面验收剧", "episodes": 3},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _post_state(db_session, project: dict, *, ratio: str = "9:16") -> Project:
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
        label="封面验收片段",
        actor_user_id=None,
        episode_number=1,
    )
    return asset.code


def _render(client, admin, db_session, ffmpeg_binary, project: dict) -> dict:
    row = _post_state(db_session, project)
    code = _clip(ffmpeg_binary, db_session, row, f"cover-{uuid.uuid4().hex[:6]}.mp4")
    created = client.post(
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
            "note": "封面验收",
        },
    )
    assert created.status_code == 201, created.text
    frozen = client.post(
        f"/api/v1/timelines/{created.json()['data']['version']}/freeze",
        headers=admin["headers"],
    )
    assert frozen.status_code == 200, frozen.text
    rendered = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/render",
        headers=admin["headers"],
        json={"width": 540, "height": 960, "fps": 25},
    )
    assert rendered.status_code == 201, rendered.text
    return rendered.json()["data"]


def test_episode_covers_cover_all_layouts(client, admin, db_session, ffmpeg_binary):
    project = _project(client, admin)
    _render(client, admin, db_session, ffmpeg_binary, project)

    response = client.post(
        f"/api/v1/projects/{project['record_id']}/covers",
        headers=admin["headers"],
        json={"scope": "episode", "episode_number": 1},
    )
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert [item["layout_code"] for item in body["items"]] == [
        item["code"] for item in COVER_LAYOUTS
    ]
    assert body["created"] == 3
    assert body["summary"] == "共 3 张，新生成 3 张，复用 0 张"
    for item in body["items"]:
        path = storage.resolve(item["storage_key"])
        assert path.is_file()
        probed = media.probe(path)
        assert (probed["width"], probed["height"]) == (item["width"], item["height"])
        assert item["asset"].startswith("素材-")

    listed = client.get(
        f"/api/v1/projects/{project['record_id']}/covers", headers=admin["headers"]
    )
    assert listed.status_code == 200, listed.text
    assert [item["layout_code"] for item in listed.json()["data"]] == [
        item["code"] for item in COVER_LAYOUTS
    ]


def test_regenerate_reuses_existing_layouts(client, admin, db_session, ffmpeg_binary):
    project = _project(client, admin)
    _render(client, admin, db_session, ffmpeg_binary, project)
    first = client.post(
        f"/api/v1/projects/{project['record_id']}/covers",
        headers=admin["headers"],
        json={"scope": "episode", "episode_number": 1, "layouts": ["cover_vertical"]},
    )
    assert first.status_code == 201, first.text
    assert first.json()["data"]["created"] == 1

    second = client.post(
        f"/api/v1/projects/{project['record_id']}/covers",
        headers=admin["headers"],
        json={"scope": "episode", "episode_number": 1},
    )
    assert second.status_code == 201, second.text
    body = second.json()["data"]
    assert body["created"] == 2
    assert body["reused"] == 1
    vertical = next(item for item in body["items"] if item["layout_code"] == "cover_vertical")
    assert vertical["status"] == "existing"


def test_project_cover_uses_episode_range(client, admin, db_session, ffmpeg_binary):
    project = _project(client, admin)
    _render(client, admin, db_session, ffmpeg_binary, project)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/covers",
        headers=admin["headers"],
        json={"scope": "project", "layouts": ["cover_horizontal"]},
    )
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["title"] == "封面验收剧"
    assert body["subtitle"] == "全 1 集"
    assert body["items"][0]["layout_code"] == "cover_horizontal"


def test_covers_without_output_are_rejected(client, admin, db_session):
    project = _project(client, admin)
    _post_state(db_session, project)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/covers",
        headers=admin["headers"],
        json={"scope": "episode", "episode_number": 1},
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "COVER_SOURCE_MISSING"

    unknown = client.post(
        f"/api/v1/projects/{project['record_id']}/covers",
        headers=admin["headers"],
        json={"scope": "episode", "episode_number": 1, "layouts": ["cover_ultra"]},
    )
    assert unknown.status_code in (409, 422), unknown.text


def test_delivery_package_carries_covers(client, admin, db_session, ffmpeg_binary):
    """封面既然已登记，交付包就应带上，且清单里逐张给出档位与校验和。"""
    import io
    import json
    import uuid as uuid_module
    import zipfile

    from app.domains.delivery import service as delivery_service
    from app.domains.delivery.models import EpisodeOutput

    project = _project(client, admin)
    rendered = _render(client, admin, db_session, ffmpeg_binary, project)
    created = client.post(
        f"/api/v1/projects/{project['record_id']}/covers",
        headers=admin["headers"],
        json={"scope": "episode", "episode_number": 1},
    )
    assert created.status_code == 201, created.text

    row = db_session.get(Project, uuid_module.UUID(project["record_id"]))
    covers = covers_service.covers_for_delivery(db_session, row)
    assert [item["layout_code"] for item in covers] == [item["code"] for item in COVER_LAYOUTS]

    output = db_session.get(EpisodeOutput, uuid_module.UUID(rendered["record_id"]))
    archive_bytes, manifest, file_count = delivery_service._write_delivery_archive(
        project=row,
        package_code="DP-TEST-01",
        outputs={1: output},
        generated_at="2026-12-02T00:00:00+00:00",
        covers=covers,
    )
    assert file_count == 1 + len(COVER_LAYOUTS)
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        names = archive.namelist()
        assert "EP01.mp4" in names
        assert sum(1 for name in names if name.startswith("COVERS/")) == len(COVER_LAYOUTS)
        stored = json.loads(archive.read("manifest.json").decode("utf-8"))
    assert [item["layout_code"] for item in stored["covers"]] == [
        item["code"] for item in COVER_LAYOUTS
    ]
    assert all(item["checksum"] for item in stored["covers"])
    assert manifest["covers"] == stored["covers"]
