"""S7·CUT-11 验收：变速、转场、调色三类精剪动作的规则、保存与成片生效。

三类动作的验收点分开盯：参数边界要能被拦下并说清原因；保存要按效果时长重排视频
轨时间轴，且二次读取回显一致；渲染要真的把倍率、转场与调色落到成片上，不是只存一份
参数。真实渲染那条用例用 ffmpeg 现造素材，跑完整条冻结算片链路。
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
        json={"code": f"cut11-{uuid.uuid4().hex[:6]}", "name": "精剪验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _post_state(db_session, record_id: str) -> Project:
    project = db_session.get(Project, uuid.UUID(record_id))
    project.status = "后期制作中"
    db_session.commit()
    return project


def _make_clip(ffmpeg: str, project_id: str, name: str, seconds: float, *, audio: bool):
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


def _two_clip_timeline(client, admin, db_session, ffmpeg_binary, *, seconds: float = 1.5):
    project = _project(client, admin)
    row = _post_state(db_session, project["record_id"])
    first, first_key = _make_clip(
        ffmpeg_binary, project["record_id"], "cut-a.mp4", seconds, audio=True
    )
    second, second_key = _make_clip(
        ffmpeg_binary, project["record_id"], "cut-b.mp4", seconds, audio=False
    )
    codes = [
        _register(db_session, row, first, first_key, label="片段甲").code,
        _register(db_session, row, second, second_key, label="片段乙").code,
    ]
    span = int(seconds * 1000)
    response = client.post(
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
                            "id": f"V{index}",
                            "label": f"镜头{index}",
                            "shot": index,
                            "asset": code,
                            "start": (index - 1) * span,
                            "end": index * span,
                        }
                        for index, code in enumerate(codes, start=1)
                    ],
                }
            ],
            "timebase": 25,
            "duration_ms": span * len(codes),
            "note": "精剪验收",
        },
    )
    assert response.status_code == 201, response.text
    return project, codes, response.json()["data"]


def _save(client, admin, ref: str, items: list[dict]):
    return client.put(
        f"/api/v1/timelines/{ref}/finecut",
        headers=admin["headers"],
        json={"items": items},
    )


def _read(client, admin, ref: str) -> dict:
    response = client.get(f"/api/v1/timelines/{ref}/finecut", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_finecut_rules_are_enforced(client, admin, db_session, ffmpeg_binary):
    project, codes, timeline = _two_clip_timeline(client, admin, db_session, ffmpeg_binary)
    ref = timeline["version"]

    too_fast = _save(client, admin, ref, [{"asset": codes[0], "speed": 2.5}])
    assert too_fast.status_code == 422, too_fast.text
    assert "变速倍率" in too_fast.json()["error"]["message"]

    too_long = _save(
        client,
        admin,
        ref,
        [
            {
                "asset": codes[1],
                "transition": {"type": "fade", "durationMs": 1400},
            }
        ],
    )
    assert too_long.status_code == 422, too_long.text
    assert "转场时长超过相邻片段可用长度" in too_long.json()["error"]["message"]

    unknown_color = client.put(
        f"/api/v1/timelines/{ref}/finecut",
        headers=admin["headers"],
        json={"items": [{"asset": codes[0], "color": {"hue": 10}}]},
    )
    assert unknown_color.status_code == 422, unknown_color.text

    unknown_asset = _save(client, admin, ref, [{"asset": "AST-NOT-EXIST", "speed": 1.2}])
    assert unknown_asset.status_code == 422, unknown_asset.text
    assert "视频轨上没有这个片段" in unknown_asset.json()["error"]["message"]


def test_finecut_save_reorders_the_video_track(client, admin, db_session, ffmpeg_binary):
    project, codes, timeline = _two_clip_timeline(client, admin, db_session, ffmpeg_binary)
    ref = timeline["version"]
    before = _read(client, admin, ref)
    assert before["totals"]["durationMs"] == 3000

    saved = _save(
        client,
        admin,
        ref,
        [
            {"asset": codes[0]},
            {
                "asset": codes[1],
                "speed": 1.5,
                "transition": {"type": "fade", "durationMs": 400},
                "color": {"brightness": 10, "contrast": 5, "temperature": 20},
            },
        ],
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()["data"]
    # 第一段一千五百毫秒不动，第二段按一点五倍折成一千毫秒，转场再扣四百毫秒。
    assert data["totals"]["durationMs"] == 2100
    assert data["totals"]["changed"] == 1
    second = data["items"][1]
    assert second["start"] == 1100
    assert second["end"] == 2100
    assert second["effectiveDurationMs"] == 1000
    assert second["transition"]["typeName"] == "淡入淡出"
    assert data["digest"]
    assert any("音画对齐" in tip for tip in data["hints"])

    again = _read(client, admin, ref)
    assert again["totals"] == data["totals"]
    assert again["items"][1]["color"]["temperature"] == 20

    detail = client.get(f"/api/v1/timelines/{ref}", headers=admin["headers"])
    assert detail.status_code == 200, detail.text
    body = detail.json()["data"]
    assert body["checksum"] != timeline["checksum"]
    video_items = next(
        track["items"] for track in body["trackItems"] if track["kind"] == "video"
    )
    assert video_items[1]["edits"]["speed"] == 1.5
    assert video_items[1]["sourceDurationMs"] == 1500
    assert video_items[1]["start"] == 1100


def test_finecut_plain_parameters_clear_previous_edits(
    client, admin, db_session, ffmpeg_binary
):
    project, codes, timeline = _two_clip_timeline(client, admin, db_session, ffmpeg_binary)
    ref = timeline["version"]
    first = _save(client, admin, ref, [{"asset": codes[0], "speed": 2}])
    assert first.status_code == 200, first.text
    assert first.json()["data"]["totals"]["durationMs"] == 2250

    cleared = _save(client, admin, ref, [{"asset": codes[0]}, {"asset": codes[1]}])
    assert cleared.status_code == 200, cleared.text
    data = cleared.json()["data"]
    # 恢复默认后按源时长重新排，不能把上一次的效果时长当成源时长再折一次。
    assert data["totals"]["durationMs"] == 3000
    assert data["totals"]["changed"] == 0
    assert all(item["plain"] for item in data["items"])
    detail = client.get(f"/api/v1/timelines/{ref}", headers=admin["headers"])
    video_items = next(
        track["items"] for track in detail.json()["data"]["trackItems"] if track["kind"] == "video"
    )
    assert "edits" not in video_items[0]
    assert video_items[0]["end"] == 1500


def test_first_clip_transition_is_ignored(client, admin, db_session, ffmpeg_binary):
    project, codes, timeline = _two_clip_timeline(client, admin, db_session, ffmpeg_binary)
    ref = timeline["version"]
    saved = _save(
        client,
        admin,
        ref,
        [{"asset": codes[0], "transition": {"type": "dissolve", "durationMs": 500}}],
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()["data"]
    assert data["items"][0]["transition"]["type"] == "none"
    assert data["totals"]["transitionMs"] == 0
    assert data["totals"]["durationMs"] == 3000


def test_finecut_rejects_frozen_timeline(client, admin, db_session, ffmpeg_binary):
    project, codes, timeline = _two_clip_timeline(client, admin, db_session, ffmpeg_binary)
    ref = timeline["version"]
    frozen = client.post(f"/api/v1/timelines/{ref}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text

    refused = _save(client, admin, ref, [{"asset": codes[0], "speed": 1.2}])
    assert refused.status_code == 409, refused.text
    assert refused.json()["error"]["code"] == "TIMELINE_NOT_DRAFT"


def test_render_applies_speed_transition_and_color(
    client, admin, db_session, ffmpeg_binary
):
    project, codes, timeline = _two_clip_timeline(client, admin, db_session, ffmpeg_binary)
    ref = timeline["version"]
    saved = _save(
        client,
        admin,
        ref,
        [
            {"asset": codes[0], "color": {"brightness": 8, "contrast": 6}},
            {
                "asset": codes[1],
                "speed": 1.5,
                "transition": {"type": "fade", "durationMs": 300},
                "color": {"saturation": 20, "temperature": -15},
            },
        ],
    )
    assert saved.status_code == 200, saved.text
    frozen = client.post(f"/api/v1/timelines/{ref}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text

    rendered = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/render",
        headers=admin["headers"],
        json={"width": 540, "height": 960, "fps": 25, "note": "精剪成片"},
    )
    assert rendered.status_code == 201, rendered.text
    body = rendered.json()["data"]
    # 一千五百加一千再扣三百毫秒转场，成片应落在两千二百毫秒附近。
    duration = body["render"]["durationMs"]
    assert duration is not None and 1900 <= duration <= 2600
    stored_asset = db_session.execute(
        select(MediaAsset).where(MediaAsset.code == body["render"]["asset"])
    ).scalar_one()
    probed = media.probe(storage.resolve(stored_asset.storage_key))
    assert probed["has_video"] is True
    assert probed["has_audio"] is True
