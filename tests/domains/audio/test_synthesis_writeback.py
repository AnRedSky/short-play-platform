"""S2·AUD-04：语音合成成功回写音频台账，无文件不建空记录。"""

import io
import uuid
import wave
from types import SimpleNamespace

from app.domains.audio import service as audio_service
from app.domains.audio.models import AudioAsset
from app.domains.projects.models import Project
from app.infrastructure import storage


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"sw-{uuid.uuid4().hex[:6]}", "name": "Synthesis Pilot", "budget": 100},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _wav(seconds: float = 0.2, rate: int = 8000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


def _task(project, capability: str = "tts"):
    return SimpleNamespace(
        id=uuid.uuid4(), project_id=project.id, capability=SimpleNamespace(value=capability)
    )


def test_synthesis_success_writes_playable_audio_row(client, admin, db_session) -> None:
    data = _project(client, admin)
    project = db_session.get(Project, uuid.UUID(data["record_id"]))
    payload = _wav()
    key = storage.build_key(project.id, "tts.wav", prefix="generated")
    storage.write_bytes(key, payload)

    row = audio_service.register_synthesis_result(
        db_session,
        task=_task(project),
        output={
            "storage_key": key,
            "mime_type": "audio/wav",
            "size_bytes": len(payload),
            "checksum": storage.checksum_of(payload),
        },
    )
    db_session.commit()

    assert row is not None
    assert row.kind == "对白"
    assert row.origin == "合成"
    assert row.status == "已通过"
    assert row.media_asset_id is not None
    assert audio_service.serialize_audio_asset(row)["file_missing"] is False


def test_synthesis_without_file_writes_nothing(client, admin, db_session) -> None:
    data = _project(client, admin)
    project = db_session.get(Project, uuid.UUID(data["record_id"]))
    task = _task(project)

    assert audio_service.register_synthesis_result(db_session, task=task, output={}) is None
    assert (
        audio_service.register_synthesis_result(
            db_session,
            task=task,
            output={"storage_key": "generated/x.png", "mime_type": "image/png"},
        )
        is None
    )
    db_session.commit()
    assert db_session.query(AudioAsset).filter(AudioAsset.project_id == project.id).count() == 0
