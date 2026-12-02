"""S5·AST-10 验收：音频素材与音频台账双向对齐。

一条音频在两处出现，最容易出现「素材已换文件、台账还指旧路径」和「素材授权已
过期、台账仍显示可用」。这里按上传建账、素材改则台账改、台账改则素材改三条
路径逐条核对。
"""

import subprocess
import uuid
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from app.domains.assets.models import MediaAsset
from app.domains.audio import ledger_sync
from app.domains.audio.models import AudioAsset
from app.infrastructure.media import MediaBinaries


def _wav(tmp_path: Path, name: str, seconds: int = 1, rate: int = 44100) -> bytes:
    binaries = MediaBinaries()
    target = tmp_path / name
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            binaries.require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate={rate}:duration={seconds}",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target.read_bytes()


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"aud-{uuid.uuid4().hex[:6]}", "title": "Audio Ledger Pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _upload_audio(client, admin, project_id: str, data: bytes, title: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": ("theme.wav", data, "audio/wav")},
        data={"title": title},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _ledger(client, admin, project_id: str, code: str) -> dict:
    listed = client.get(
        f"/api/v1/audio-assets?project={project_id}", headers=admin["headers"]
    )
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    return next(row for row in rows if row["code"] == code)


def test_upload_creates_ledger_entry_pointing_at_the_same_file(
    client, admin, db_session, tmp_path
) -> None:
    project = _project(client, admin)
    asset = _upload_audio(client, admin, project["record_id"], _wav(tmp_path, "a.wav"), "片头主题")

    entry = db_session.scalar(
        select(AudioAsset).where(AudioAsset.media_asset_id == uuid.UUID(asset["id"]))
    )
    media = db_session.get(MediaAsset, uuid.UUID(asset["id"]))
    assert entry is not None
    # 两处指向同一文件是这条链路的地基，文件键与时长都不允许各写一套。
    assert entry.storage_key == media.storage_key
    assert entry.duration_ms == int(media.duration_ms or 0)
    assert entry.origin == "上传"
    assert entry.sample_rate == 44100

    listed = _ledger(client, admin, project["record_id"], entry.code)
    assert listed["name"] == "片头主题"
    assert listed["media_asset_id"] == asset["id"]


def test_authorization_moves_from_asset_to_ledger(client, admin, db_session, tmp_path) -> None:
    project = _project(client, admin)
    asset = _upload_audio(client, admin, project["record_id"], _wav(tmp_path, "b.wav"), "雨声底噪")
    entry = db_session.scalar(
        select(AudioAsset).where(AudioAsset.media_asset_id == uuid.UUID(asset["id"]))
    )
    expires = date.today() + timedelta(days=90)

    patched = client.patch(
        f"/api/v1/assets/{asset['id']}/authorization",
        headers=admin["headers"],
        json={"status": "cleared", "scope": "仅本剧使用", "expires_at": f"{expires}T00:00:00Z"},
    )
    assert patched.status_code == 200, patched.text

    db_session.expire_all()
    row = db_session.get(AudioAsset, entry.id)
    assert row.rights_expires_on == expires
    assert row.rights_note == "仅本剧使用"


def test_ledger_rights_write_back_to_asset(client, admin, db_session, tmp_path) -> None:
    project = _project(client, admin)
    asset = _upload_audio(client, admin, project["record_id"], _wav(tmp_path, "c.wav"), "打击乐")
    entry = db_session.scalar(
        select(AudioAsset).where(AudioAsset.media_asset_id == uuid.UUID(asset["id"]))
    )
    expires = date.today() + timedelta(days=30)

    updated = client.patch(
        f"/api/v1/audio-assets/{entry.code}",
        headers=admin["headers"],
        json={"rights_note": "授权至年底", "rights_expires_on": expires.isoformat()},
    )
    assert updated.status_code == 200, updated.text

    db_session.expire_all()
    media = db_session.get(MediaAsset, uuid.UUID(asset["id"]))
    assert media.authorization_scope == "授权至年底"
    assert media.authorization_expires_at.date() == expires


def test_backfill_covers_existing_audio_assets_once(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_id = uuid.UUID(project["record_id"])
    media = MediaAsset(
        project_id=project_id,
        code=f"AS-{uuid.uuid4().hex[:8].upper()}",
        kind="audio",
        title="存量配乐",
        storage_key="uploads/legacy-theme.wav",
        mime_type="audio/wav",
        checksum="c" * 64,
        duration_ms=8000,
        metadata_json={"sample_rate": 48000},
        status="registered",
    )
    db_session.add(media)
    db_session.commit()

    first = ledger_sync.backfill(db_session, project_ids=[project_id])
    db_session.commit()
    assert first["created"] == 1
    entry = db_session.scalar(
        select(AudioAsset).where(AudioAsset.media_asset_id == media.id)
    )
    assert entry.storage_key == media.storage_key
    assert entry.duration_ms == 8000
    assert entry.sample_rate == 48000
    # 重复执行不重复建账，存量回填才能放心重跑。
    second = ledger_sync.backfill(db_session, project_ids=[project_id])
    db_session.commit()
    assert second["created"] == 0
