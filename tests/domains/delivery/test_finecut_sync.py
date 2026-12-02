"""S7·CUT-11 补强：精剪后音频轨与字幕轨按新时间轴对齐。

验收点分开盯：映射本身要逐段正确（变速压缩段内、转场叠加段间、两头与空隙有定义）；
音频只平移不变速、字幕起止都缩放；越过片尾的条目要截断并计数；同一参数二次保存
不能产生漂移，复位回默认后要能退回原位。
"""

import hashlib
import uuid
from pathlib import Path

from app.domains.assets import service as assets_service
from app.domains.delivery import finecut
from app.domains.projects.models import Project
from app.infrastructure import storage


def _video_items(spans: list[int]) -> list[dict]:
    items = []
    cursor = 0
    for index, span in enumerate(spans, start=1):
        items.append(
            {
                "id": f"V{index}",
                "asset": f"AST-{index}",
                "label": f"镜头{index}",
                "start": cursor,
                "end": cursor + span,
            }
        )
        cursor += span
    return items


def _plan(items: list[dict], payload: list[dict]) -> dict:
    return finecut.normalize(payload, video_items=items)


def test_time_map_compresses_inside_the_clip_and_drifts_after_transition():
    items = _video_items([1500, 1500])
    normalized = _plan(
        items,
        [
            {"asset": "AST-1"},
            {
                "asset": "AST-2",
                "speed": 1.5,
                "transition": {"type": "fade", "durationMs": 400},
            },
        ],
    )
    segments = finecut.build_time_map(items, normalized["items"])
    assert [segment["newStart"] for segment in segments] == [0, 1100]
    # 段内按倍率压缩：第二段中点由两千二百五十毫秒挪到一千六百毫秒。
    assert finecut.remap_point(segments, 2250) == 1600
    # 段首仍是段首，段前与段后按边界线性补齐。
    assert finecut.remap_point(segments, 1100) == 1100
    assert finecut.remap_point(segments, 0) == 0
    assert finecut.remap_point(segments, 3200) == 2300


def test_audio_moves_without_changing_length_and_subtitles_scale():
    items = _video_items([1500, 1500])
    normalized = _plan(
        items,
        [{"asset": "AST-1"}, {"asset": "AST-2", "speed": 2}],
    )
    segments = finecut.build_time_map(items, normalized["items"])
    tracks = [
        {"kind": "video", "items": items},
        {
            "kind": "dialogue",
            "items": [{"id": "D1", "asset": "AUD-1", "start": 1500, "end": 2100}],
        },
        {"kind": "music", "items": [{"id": "M1", "asset": "AUD-2", "start": 0, "end": 3000}]},
        {
            "kind": "subtitle",
            "items": [{"id": "S1", "text": "台词一", "start": 1500, "end": 3000}],
        },
    ]
    rebuilt, stats = finecut.remap_tracks(tracks, segments, 2250)

    dialogue = rebuilt[1]["items"][0]
    # 对白只挪起点，六百毫秒的时长原样保留，不按倍率压短。
    assert dialogue["start"] == 1500
    assert dialogue["end"] == 2100

    music = rebuilt[2]["items"][0]
    assert music["start"] == 0
    # 音乐原本铺满三秒，成片只剩两千二百五十毫秒，按片尾截断并计一次。
    assert music["end"] == 2250
    assert stats["trimmed"] == 1

    subtitle = rebuilt[3]["items"][0]
    # 字幕起止都缩放：起点跟第二段对齐，终点收到新片尾（同一条也计一次截断）。
    assert subtitle["start"] == 1500
    assert subtitle["end"] == 2250
    assert stats["audioMoved"] == 0
    assert stats["subtitleMoved"] == 1


def test_sync_card_reports_untouched_state_before_first_save():
    card = finecut.sync_card(None, total_ms=3000)
    assert card["aligned"] is False
    assert card["audio"] == {"clips": 0, "moved": 0}
    assert "保存精剪后" in card["note"]


# ---- 接口级：保存、再读、二次保存不改位置、复位退回原位 ----


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"cut11sync-{uuid.uuid4().hex[:6]}", "name": "精剪音画同步"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _post_state(db_session, record_id: str) -> Project:
    project = db_session.get(Project, uuid.UUID(record_id))
    project.status = "后期制作中"
    db_session.commit()
    return project


def _fake_clip(project_id: str, name: str) -> tuple[Path, str]:
    """精剪保存不读媒体内容，用占位文件登记素材即可，省掉一次真实转码。"""
    key = storage.build_key(uuid.UUID(project_id), name)
    path = storage.resolve(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + name.encode("utf-8"))
    return path, key


def _timeline_with_audio_and_subtitle(client, admin, db_session):
    project = _project(client, admin)
    row = _post_state(db_session, project["record_id"])
    codes = []
    for index in (1, 2):
        path, key = _fake_clip(project["record_id"], f"sync-{index}.mp4")
        asset = assets_service.ensure_generated_asset(
            db_session,
            project=row,
            storage_key=key,
            mime_type="video/mp4",
            size_bytes=path.stat().st_size,
            checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
            label=f"片段{index}",
            actor_user_id=None,
            episode_number=1,
        )
        codes.append(asset.code)
    span = 1500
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
                },
                {
                    "kind": "dialogue",
                    "name": "对白轨",
                    "items": [
                        {"id": "D1", "label": "对白一", "start": 1600, "end": 2100},
                    ],
                },
                {
                    "kind": "subtitle",
                    "name": "字幕轨",
                    "items": [
                        {"id": "S1", "text": "第二段台词", "start": 1500, "end": 3000},
                    ],
                },
            ],
            "timebase": 25,
            "duration_ms": 3000,
            "note": "精剪音画同步验收",
        },
    )
    assert response.status_code == 201, response.text
    return codes, response.json()["data"]


def _save(client, admin, ref: str, items: list[dict]):
    return client.put(
        f"/api/v1/timelines/{ref}/finecut",
        headers=admin["headers"],
        json={"items": items},
    )


def _tracks(ref: str, client, admin) -> dict[str, list[dict]]:
    detail = client.get(f"/api/v1/timelines/{ref}", headers=admin["headers"])
    assert detail.status_code == 200, detail.text
    return {track["kind"]: track["items"] for track in detail.json()["data"]["trackItems"]}


def test_save_aligns_audio_and_subtitle_and_reads_back(
    client, admin, db_session
):
    codes, timeline = _timeline_with_audio_and_subtitle(client, admin, db_session)
    ref = timeline["version"]

    before = client.get(f"/api/v1/timelines/{ref}/finecut", headers=admin["headers"])
    assert before.status_code == 200, before.text
    assert before.json()["data"]["sync"]["aligned"] is False

    saved = _save(
        client,
        admin,
        ref,
        [{"asset": codes[0]}, {"asset": codes[1], "speed": 2}],
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()["data"]
    assert data["totals"]["durationMs"] == 2250
    sync = data["sync"]
    assert sync["aligned"] is True
    assert sync["audio"]["clips"] == 1
    assert sync["subtitle"]["clips"] == 1
    assert any("已对齐" in tip for tip in data["hints"])
    assert any("音画对齐" in tip for tip in data["hints"])

    tracks = _tracks(ref, client, admin)
    dialogue = tracks["dialogue"][0]
    # 二倍速后第二段起点由三千毫秒挪到一千五百毫秒：一千六百毫秒的对白落到一千五百五十毫秒，
    # 自身五百毫秒的时长不变，只平移不变速。
    assert dialogue["start"] == 1550
    assert dialogue["end"] - dialogue["start"] == 500
    subtitle = tracks["subtitle"][0]
    assert subtitle["start"] == 1500
    assert subtitle["end"] == 2250

    again = client.get(f"/api/v1/timelines/{ref}/finecut", headers=admin["headers"])
    assert again.json()["data"]["sync"] == sync


def test_second_save_with_same_parameters_does_not_drift(client, admin, db_session):
    codes, timeline = _timeline_with_audio_and_subtitle(client, admin, db_session)
    ref = timeline["version"]
    payload = [{"asset": codes[0], "speed": 1.5}, {"asset": codes[1], "speed": 2}]

    first = _save(client, admin, ref, payload)
    assert first.status_code == 200, first.text
    first_tracks = _tracks(ref, client, admin)

    second = _save(client, admin, ref, payload)
    assert second.status_code == 200, second.text
    second_tracks = _tracks(ref, client, admin)

    assert second_tracks["dialogue"] == first_tracks["dialogue"]
    assert second_tracks["subtitle"] == first_tracks["subtitle"]


def test_reset_to_plain_puts_audio_and_subtitle_back(client, admin, db_session):
    codes, timeline = _timeline_with_audio_and_subtitle(client, admin, db_session)
    ref = timeline["version"]
    payload = [{"asset": codes[0]}, {"asset": codes[1], "speed": 2}]
    saved = _save(client, admin, ref, payload)
    assert saved.status_code == 200, saved.text

    reset = _save(client, admin, ref, [{"asset": codes[0]}, {"asset": codes[1]}])
    assert reset.status_code == 200, reset.text
    assert reset.json()["data"]["totals"]["durationMs"] == 3000
    tracks = _tracks(ref, client, admin)
    assert tracks["dialogue"][0]["start"] == 1600
    assert tracks["subtitle"][0] == {"id": "S1", "text": "第二段台词", "start": 1500, "end": 3000}


def test_timeline_duration_follows_finecut(client, admin, db_session):
    codes, timeline = _timeline_with_audio_and_subtitle(client, admin, db_session)
    ref = timeline["version"]
    payload = [{"asset": codes[0]}, {"asset": codes[1], "speed": 2}]
    saved = _save(client, admin, ref, payload)
    assert saved.status_code == 200, saved.text
    detail = client.get(f"/api/v1/timelines/{ref}", headers=admin["headers"])
    # 时间线自身的时长跟着精剪走，页面不再显示重排前的旧时长。
    assert detail.json()["data"]["duration"] == "2 秒"
