"""SBD-11 角色视觉基线：定基线、跨集挂载、版本升级待核与素材换版偏离。"""

import uuid

from app.domains.assets.models import AssetVersion, MediaAsset


def _project(client, admin, *, episodes=2) -> str:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"SBD11-{uuid.uuid4().hex[:6]}",
            "name": "角色基线验收项目",
            "episodes": episodes,
            "ratio": "9:16",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["record_id"]


def _character(client, admin, project_id) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/characters",
        headers=admin["headers"],
        json={"name": f"苏晚{uuid.uuid4().hex[:4]}", "role": "主角", "appearance": "短发，右眉疤"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _version(
    client, admin, character_id, *, appearance="短发，右眉疤", key="characters/su/v1.png"
) -> dict:
    response = client.post(
        f"/api/v1/characters/{character_id}/versions",
        headers=admin["headers"],
        json={"appearance": appearance, "prompt": "neutral light", "reference_storage_key": key},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _asset(db_session, project_id, checksum) -> str:
    asset = MediaAsset(
        id=uuid.uuid4(),
        project_id=project_id,
        code=f"素材-{uuid.uuid4().hex[:8]}",
        kind="image",
        title="角色定妆图",
        storage_key=f"assets/{uuid.uuid4().hex}.png",
        mime_type="image/png",
        size_bytes=1024,
        checksum=checksum,
        status="就绪",
        source="upload",
        metadata_json={},
    )
    db_session.add(asset)
    db_session.flush()
    db_session.add(
        AssetVersion(
            id=uuid.uuid4(),
            asset_id=asset.id,
            version_number=1,
            status="正式",
            storage_key=asset.storage_key,
            checksum=checksum,
            size_bytes=1024,
            mime_type="image/png",
        )
    )
    db_session.commit()
    return str(asset.id)


def test_baseline_requires_character_version(client, admin):
    project_id = _project(client, admin)
    character_id = _character(client, admin, project_id)
    response = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline",
        headers=admin["headers"],
        json={},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "baseline_reference_missing"


def test_baseline_versions_apply_to_all_episodes(client, admin):
    project_id = _project(client, admin, episodes=2)
    character_id = _character(client, admin, project_id)
    _version(client, admin, character_id)

    created = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline",
        headers=admin["headers"],
        json={"note": "定妆第一版"},
    )
    assert created.status_code == 201, created.text
    first = created.json()["data"]
    assert first["baseline_version"] == 1
    assert first["status"] == "生效"
    assert first["checksum"]

    applied = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline/apply",
        headers=admin["headers"],
        json={},
    )
    assert applied.status_code == 200, applied.text
    body = applied.json()["data"]
    assert body["check"]["checked"] == 2
    assert body["check"]["matched"] == 2
    assert body["check"]["deviated"] == 0

    again = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline",
        headers=admin["headers"],
        json={"note": "定妆第二版"},
    )
    assert again.status_code == 201, again.text
    assert again.json()["data"]["baseline_version"] == 2

    detail = client.get(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline",
        headers=admin["headers"],
    )
    assert detail.status_code == 200, detail.text
    data = detail.json()["data"]
    assert data["current"]["baseline_version"] == 2
    statuses = {row["baseline_version"]: row["status"] for row in data["history"]}
    assert statuses[1] == "已取代"
    assert statuses[2] == "生效"


def test_pending_when_character_version_upgraded(client, admin):
    project_id = _project(client, admin, episodes=1)
    character_id = _character(client, admin, project_id)
    _version(client, admin, character_id)
    client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline",
        headers=admin["headers"],
        json={},
    )
    _version(
        client,
        admin,
        character_id,
        appearance="短发，右眉疤，换了长发",
        key="characters/su/v2.png",
    )

    applied = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline/apply",
        headers=admin["headers"],
        json={"episodes": [1]},
    )
    assert applied.status_code == 200, applied.text
    check = applied.json()["data"]["check"]
    assert check["pending"] == 1
    assert check["deviated"] == 0
    assert "升到 v2" in check["deviations"][0]["reason"]


def test_deviation_when_baseline_asset_replaced(client, admin, db_session):
    project_id = _project(client, admin, episodes=1)
    character_id = _character(client, admin, project_id)
    _version(client, admin, character_id)
    asset_id = _asset(db_session, project_id, "a" * 64)

    created = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline",
        headers=admin["headers"],
        json={"asset_id": asset_id},
    )
    assert created.status_code == 201, created.text
    assert created.json()["data"]["checksum"] == "a" * 64

    first = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline/apply",
        headers=admin["headers"],
        json={"episodes": [1]},
    )
    assert first.json()["data"]["check"]["matched"] == 1

    db_session.add(
        AssetVersion(
            id=uuid.uuid4(),
            asset_id=uuid.UUID(asset_id),
            version_number=2,
            status="正式",
            storage_key=f"assets/{uuid.uuid4().hex}.png",
            checksum="b" * 64,
            size_bytes=2048,
            mime_type="image/png",
        )
    )
    db_session.commit()

    again = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline/apply",
        headers=admin["headers"],
        json={"episodes": [1]},
    )
    assert again.status_code == 200, again.text
    check = again.json()["data"]["check"]
    assert check["deviated"] == 1
    assert "已换版" in check["deviations"][0]["reason"]

    overview = client.get(
        f"/api/v1/projects/{project_id}/visual-baselines", headers=admin["headers"]
    )
    assert overview.status_code == 200, overview.text
    data = overview.json()["data"]
    assert data["totals"]["deviated"] >= 1
    assert "偏离基线" in data["text"]


def test_apply_rejects_episode_out_of_range(client, admin):
    project_id = _project(client, admin, episodes=2)
    character_id = _character(client, admin, project_id)
    _version(client, admin, character_id)
    client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline",
        headers=admin["headers"],
        json={},
    )
    response = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline/apply",
        headers=admin["headers"],
        json={"episodes": [5]},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "baseline_episode_out_of_range"


def test_apply_without_baseline_is_rejected(client, admin):
    project_id = _project(client, admin, episodes=1)
    character_id = _character(client, admin, project_id)
    response = client.post(
        f"/api/v1/projects/{project_id}/characters/{character_id}/visual-baseline/apply",
        headers=admin["headers"],
        json={},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "baseline_missing"
