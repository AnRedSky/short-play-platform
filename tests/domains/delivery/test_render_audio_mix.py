"""S2·CUT-06：冻结时间线渲染成片时混入对白、音乐、音效轨。

成片必须同时具备视频流与音频流，音频轨起点延后到片段起点，终点由成片时长截断；
声明了引用却取不到的音频片段一律拒绝出片，不能静默产出一版没有声音的成片。
"""

import hashlib
import io
import shutil
import subprocess
import uuid
import wave
from datetime import date, timedelta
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
        json={"code": f"mix-{uuid.uuid4().hex[:6]}", "name": "混音验收", "budget": 100},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _post_state(db_session, record_id: str) -> Project:
    project = db_session.get(Project, uuid.UUID(record_id))
    project.status = "后期制作中"
    db_session.commit()
    return project


def _make_clip(ffmpeg: str, project_id: str, name: str, seconds: float) -> tuple[Path, str]:
    key = storage.build_key(uuid.UUID(project_id), name)
    path = storage.resolve(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x240:rate=25",
        "-t",
        f"{seconds}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    subprocess.run(command, check=True, capture_output=True)  # noqa: S603
    return path, key


def _make_audio(project_id: str, name: str, seconds: float) -> tuple[Path, str]:
    key = storage.build_key(uuid.UUID(project_id), name, prefix="audio")
    path = storage.resolve(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x01" * int(8000 * seconds))
    path.write_bytes(buffer.getvalue())
    return path, key


def _register(db_session, project: Project, path: Path, key: str, *, label: str, mime: str):
    return assets_service.ensure_generated_asset(
        db_session,
        project=project,
        storage_key=key,
        mime_type=mime,
        size_bytes=path.stat().st_size,
        checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
        label=label,
        actor_user_id=None,
        episode_number=1,
    )


def _audio_entry(client, admin, project, media_row, *, kind: str = "配乐", name: str) -> str:
    created = client.post(
        "/api/v1/audio-assets",
        headers=admin["headers"],
        json={
            "project": project["id"],
            "kind": kind,
            "name": name,
            "source": "平台合成",
            "rights_note": "平台内部合成，不涉及第三方授权",
            "rights_expires_on": (date.today() + timedelta(days=30)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    code = created.json()["data"]["code"]
    attached = client.post(
        f"/api/v1/audio-assets/{code}/file",
        headers=admin["headers"],
        json={"media": media_row.code},
    )
    assert attached.status_code == 200, attached.text
    approved = client.patch(
        f"/api/v1/audio-assets/{code}",
        headers=admin["headers"],
        json={"status": "已通过"},
    )
    assert approved.status_code == 200, approved.text
    return code


def _timeline(client, admin, project, tracks: list[dict], seconds: int) -> dict:
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "tracks": tracks,
            "timebase": 25,
            "duration_ms": seconds * 1000,
            "note": "混音验收",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _freeze(client, admin, timeline: dict) -> None:
    response = client.post(
        f"/api/v1/timelines/{timeline['record_id']}/freeze", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text


def _render(client, admin, project):
    return client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/render",
        headers=admin["headers"],
        json={"width": 540, "height": 960, "fps": 25, "note": "混音验收"},
    )


def _prepared(ffmpeg_binary, client, admin, db_session):
    """一集基础素材：一段无原声画面 + 对白与配乐两条已就绪音频。"""
    project = _project(client, admin)
    row = _post_state(db_session, project["record_id"])
    clip_path, clip_key = _make_clip(
        ffmpeg_binary, project["record_id"], "mix-clip.mp4", 1.5
    )
    video = _register(db_session, row, clip_path, clip_key, label="混音画面", mime="video/mp4")
    dialogue_path, dialogue_key = _make_audio(project["record_id"], "dialogue.wav", 0.8)
    dialogue_media = _register(
        db_session, row, dialogue_path, dialogue_key, label="对白", mime="audio/wav"
    )
    music_path, music_key = _make_audio(project["record_id"], "music.wav", 1.5)
    music_media = _register(
        db_session, row, music_path, music_key, label="配乐", mime="audio/wav"
    )
    dialogue = _audio_entry(client, admin, project, dialogue_media, name="第 1 集对白")
    music = _audio_entry(client, admin, project, music_media, name="第 1 集配乐")
    tracks = [
        {
            "kind": "video",
            "name": "视频轨",
            "items": [
                {
                    "id": "V1",
                    "label": "镜头1",
                    "shot": 1,
                    "asset": video.code,
                    "start": 0,
                    "end": 1500,
                }
            ],
        },
        {
            "kind": "dialogue",
            "name": "对白轨",
            "items": [{"id": "D1", "audio": dialogue, "start": 0, "end": 800}],
        },
        {
            "kind": "music",
            "name": "音乐轨",
            "items": [{"id": "M1", "audio": music, "start": 0, "end": 1500}],
        },
    ]
    return project, tracks


def test_render_mixes_dialogue_and_music_into_the_output(
    client, admin, db_session, ffmpeg_binary
) -> None:
    project, tracks = _prepared(ffmpeg_binary, client, admin, db_session)
    timeline = _timeline(client, admin, project, tracks, seconds=2)
    _freeze(client, admin, timeline)

    response = _render(client, admin, project)
    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["render"]["hasAudio"] is True
    assert body["render"]["audioSources"] == 2
    duration = body["render"]["durationMs"]
    assert duration is not None and 1000 <= duration <= 2600

    rendered = db_session.scalar(
        select(MediaAsset).where(MediaAsset.code == body["render"]["asset"])
    )
    assert rendered is not None
    probed = media.probe(storage.resolve(rendered.storage_key))
    assert probed["has_video"] is True
    assert probed["has_audio"] is True


def test_render_skips_unbound_placeholder_audio(client, admin, db_session, ffmpeg_binary) -> None:
    """新建时间线自带的占位对白片段不带引用：不参与混音，也不该拦住出片。"""
    project = _project(client, admin)
    row = _post_state(db_session, project["record_id"])
    path, key = _make_clip(ffmpeg_binary, project["record_id"], "plain.mp4", 1.0)
    video = _register(db_session, row, path, key, label="占位画面", mime="video/mp4")
    timeline = _timeline(
        client,
        admin,
        project,
        [
            {
                "kind": "video",
                "name": "视频轨",
                "items": [{"id": "V1", "asset": video.code, "start": 0, "end": 1000}],
            },
            {
                "kind": "dialogue",
                "name": "对白轨",
                "items": [{"id": "A1", "label": "对白混音", "start": 0, "end": 1000}],
            },
        ],
        seconds=1,
    )
    _freeze(client, admin, timeline)

    response = _render(client, admin, project)
    assert response.status_code == 201, response.text
    assert response.json()["data"]["render"]["audioSources"] == 0


def test_render_refuses_when_audio_source_cannot_be_resolved(
    client, admin, db_session, ffmpeg_binary
) -> None:
    """声称引用了音频却取不到：必须给出可操作的原因，而不是出一版没声音的成片。"""
    project = _project(client, admin)
    row = _post_state(db_session, project["record_id"])
    path, key = _make_clip(ffmpeg_binary, project["record_id"], "broken.mp4", 1.0)
    video = _register(db_session, row, path, key, label="缺声画面", mime="video/mp4")
    timeline = _timeline(
        client,
        admin,
        project,
        [
            {
                "kind": "video",
                "name": "视频轨",
                "items": [{"id": "V1", "asset": video.code, "start": 0, "end": 1000}],
            },
            {
                "kind": "music",
                "name": "音乐轨",
                "items": [{"id": "M1", "audio": "AU-9999", "start": 0, "end": 1000}],
            },
        ],
        seconds=1,
    )
    _freeze(client, admin, timeline)

    response = _render(client, admin, project)
    assert response.status_code == 409, response.text
    error = response.json()["error"]
    assert error["code"] == "AUDIO_TRACK_UNAVAILABLE"
    assert error["details"]["items"][0]["ref"] == "AU-9999"
    assert error["details"]["items"][0]["state"] == "缺源"


def test_render_refuses_audio_starting_after_the_video_ends(
    client, admin, db_session, ffmpeg_binary
) -> None:
    project, tracks = _prepared(ffmpeg_binary, client, admin, db_session)
    tracks[2]["items"][0]["start"] = 4000
    tracks[2]["items"][0]["end"] = 5000
    timeline = _timeline(client, admin, project, tracks, seconds=2)
    _freeze(client, admin, timeline)

    response = _render(client, admin, project)
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "AUDIO_TRACK_UNAVAILABLE"
