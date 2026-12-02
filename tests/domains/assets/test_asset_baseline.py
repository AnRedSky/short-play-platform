"""S5·AST-09 验收：资产就绪基线给出的锁定状态、缺失清单与指纹。

基线是分镜、生成、交付三处共用的同一份口径，这里既核对逐项结论，也核对
指纹只随真实变化而变，避免下游凭感觉判断「资产齐了没」。
"""

import uuid

from sqlalchemy import select

from app.domains.assets.constants import ASSET_FORMAL, VERSION_FORMAL
from app.domains.assets.models import AssetVersion, MediaAsset
from app.domains.creation.models import ProductionScene


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"base-{uuid.uuid4().hex[:6]}", "title": "Baseline Pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _character(client, admin, project_id: str, name: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/characters",
        headers=admin["headers"],
        json={"name": name, "role": "主角"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _scene(client, admin, project_id: str, name: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/scenes",
        headers=admin["headers"],
        json={"name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _baseline(client, admin, project_id: str) -> dict:
    response = client.get(
        f"/api/v1/projects/{project_id}/asset-baseline", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_baseline_lists_missing_assets_and_locks_confirmed_ones(
    client, admin, db_session
) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    _character(client, admin, project_id, "沈砚")
    scene = _scene(client, admin, project_id, "旧码头")
    version = client.post(
        f"/api/v1/scenes/{scene['id']}/versions",
        headers=admin["headers"],
        json={"appearance": "dockside", "prompt": "wet dock at night"},
    )
    assert version.status_code == 201, version.text

    first = _baseline(client, admin, project_id)
    # 角色无版本、场景有版本但档案未确认：两类原因分开报，不混成一句「资产不全」。
    assert first["summary"]["characters"] == {"total": 1, "locked": 0, "missing": 1}
    assert first["summary"]["scenes"] == {"total": 1, "locked": 0, "missing": 1}
    reasons = {(item["kind"], item["reason"]) for item in first["missing"]}
    assert ("character", "NO_VERSION") in reasons
    assert ("scene", "NOT_CONFIRMED") in reasons
    assert first["ready"] is False

    row = db_session.scalar(
        select(ProductionScene).where(ProductionScene.id == uuid.UUID(scene["id"]))
    )
    row.status = "已确认"
    db_session.commit()

    second = _baseline(client, admin, project_id)
    assert second["summary"]["scenes"] == {"total": 1, "locked": 1, "missing": 0}
    assert second["fingerprint"] != first["fingerprint"]
    # 同一状态下重复读取指纹不变，下游才能把它当引用凭据。
    assert _baseline(client, admin, project_id)["fingerprint"] == second["fingerprint"]


def test_reference_asset_counts_only_when_formalized(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    draft = MediaAsset(
        project_id=uuid.UUID(project_id),
        code=f"AS-{uuid.uuid4().hex[:8].upper()}",
        kind="image",
        title="未正式化参考图",
        storage_key="uploads/ref-draft.png",
        mime_type="image/png",
        checksum="a" * 64,
        status="qc_passed",
    )
    formal = MediaAsset(
        project_id=uuid.UUID(project_id),
        code=f"AS-{uuid.uuid4().hex[:8].upper()}",
        kind="image",
        title="正式参考图",
        storage_key="uploads/ref-formal.png",
        mime_type="image/png",
        checksum="b" * 64,
        status=ASSET_FORMAL,
    )
    db_session.add_all([draft, formal])
    db_session.flush()
    formal_version = AssetVersion(
        asset_id=formal.id,
        version_number=1,
        status=VERSION_FORMAL,
        storage_key="uploads/ref-formal-v1.png",
        checksum="b" * 64,
        mime_type="image/png",
    )
    db_session.add(formal_version)
    db_session.flush()
    formal.formal_version_id = formal_version.id
    db_session.commit()

    report = _baseline(client, admin, project_id)
    assert report["summary"]["references"] == {"total": 2, "locked": 1, "missing": 1}
    missing = [item for item in report["missing"] if item["kind"] == "reference"]
    assert [item["name"] for item in missing] == ["未正式化参考图"]
    assert missing[0]["reason"] == "NOT_FORMAL"


def test_storyboard_freeze_records_the_baseline(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    _character(client, admin, project_id, "沈砚")
    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集"},
    )
    assert episode.status_code == 201, episode.text
    episode_id = episode.json()["data"]["id"]
    board = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1},
    )
    assert board.status_code == 201, board.text
    board_id = board.json()["data"]["id"]
    shot = client.post(
        f"/api/v1/storyboards/{board_id}/shots",
        headers=admin["headers"],
        json={"shot_number": 1, "description": "码头远景"},
    )
    assert shot.status_code == 201, shot.text
    contract = client.post(
        f"/api/v1/shots/{shot.json()['data']['id']}/contracts",
        headers=admin["headers"],
        json={"payload": {"duration_seconds": 5, "camera": "static"}},
    )
    assert contract.status_code == 201, contract.text

    frozen = client.post(f"/api/v1/storyboards/{board_id}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text
    snapshot = frozen.json()["data"]["asset_baseline"]
    # 角色档案未确认：固化仍然放行，但基线必须记下当时的缺失与指纹。
    assert snapshot["ready"] is False
    assert snapshot["missing_count"] == 1
    assert "角色「沈砚」" in snapshot["missing"][0]
    assert snapshot["fingerprint"] == _baseline(client, admin, project_id)["fingerprint"]
    assert snapshot["at"]
