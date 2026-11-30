"""B-37 验收：场地页取数来自场景档案，编号与最新版本由后端给出。"""

import uuid
from uuid import UUID

from sqlalchemy import select

from app.domains.creation.models import ProductionScene


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"loc-{uuid.uuid4().hex[:6]}", "title": "Location Pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _scene(client, admin, project_id: str, name: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/scenes",
        headers=admin["headers"],
        json={"name": name, "description": "窄街 + 邮筒"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_scene_gets_business_code_and_locations_read_it(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_id = UUID(project["record_id"])
    first = _scene(client, admin, project["record_id"], "旧城区 · 雨夜街口")
    second = _scene(client, admin, project["record_id"], "邮局旧址 · 内景")
    assert first["id"] != second["id"]

    row = db_session.scalar(
        select(ProductionScene).where(ProductionScene.id == UUID(first["id"]))
    )
    assert row is not None
    assert row.code.startswith("SC-")
    row.scene_type = "外景"
    row.lighting = "钠灯暖光 + 冷雨反射"
    row.color_tone = "冷灰 + 局部暖"
    row.layout = "窄街 + 邮筒 + 三层旧楼"
    row.props_note = "邮筒、积水、旧招牌"
    row.reference_urls = ["ref-1.png", "ref-2.png", "ref-3.png", "ref-4.png"]
    row.status = "已确认"
    db_session.commit()

    version = client.post(
        f"/api/v1/scenes/{first['id']}/versions",
        headers=admin["headers"],
        json={"appearance": "night street", "prompt": "wet asphalt, sodium lamp"},
    )
    assert version.status_code == 201, version.text

    payload = client.get(
        f"/api/v1/projects/{project_id}/locations", headers=admin["headers"]
    ).json()
    assert payload["meta"]["total"] == 2
    listed = next(item for item in payload["data"] if item["id"] == row.code)
    assert listed["name"] == "旧城区 · 雨夜街口"
    assert listed["type"] == "外景"
    assert listed["light"] == "钠灯暖光 + 冷雨反射"
    assert listed["color"] == "冷灰 + 局部暖"
    assert listed["layout"] == "窄街 + 邮筒 + 三层旧楼"
    assert listed["props"] == "邮筒、积水、旧招牌"
    assert listed["refs"] == 4
    assert listed["version"] == "v1"
    assert listed["rights"] == "AI 生成 · 无需授权"
    assert listed["status"] == "已确认"

    untouched = next(item for item in payload["data"] if item["id"] != row.code)
    assert untouched["version"] == "—"
    assert untouched["refs"] == 0


def test_locations_are_scoped_to_accessible_project(client, admin) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    response = client.get(
        f"/api/v1/projects/{missing}/locations", headers=admin["headers"]
    )
    assert response.status_code == 404
