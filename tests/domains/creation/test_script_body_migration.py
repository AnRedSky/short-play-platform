"""S3·DAT-03：剧本正文结构的存量搬迁与逐集对账。

存量只有场次与对白时，补齐后应能逐段还原；补齐可重复执行且不覆盖已改过的段落；
对账报告必须能把「差在哪一段」说清楚，供第三方复算。
"""

import uuid

from app.domains.creation import migration


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"mig-{uuid.uuid4().hex[:6]}", "title": "正文迁移验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _legacy_version(client, admin, project_id: str) -> dict:
    """建一版只有旧结构的正文：两场三对白，其中一场没有概述。"""
    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集", "synopsis": ""},
    ).json()["data"]
    script = client.post(
        f"/api/v1/episodes/{episode['id']}/scripts",
        headers=admin["headers"],
        json={"title": "第一集正文"},
    ).json()["data"]
    version = client.post(
        f"/api/v1/scripts/{script['id']}/versions",
        headers=admin["headers"],
        json={"content": "第一场 旧书店 夜 内\n林夏：还有别的版本吗？"},
    ).json()["data"]
    first = client.post(
        f"/api/v1/script-versions/{version['id']}/scenes",
        headers=admin["headers"],
        json={
            "scene_number": 1,
            "location": "旧书店",
            "time_of_day": "夜",
            "summary": "雨夜入店。",
        },
    ).json()["data"]
    second = client.post(
        f"/api/v1/script-versions/{version['id']}/scenes",
        headers=admin["headers"],
        json={"scene_number": 2, "location": "街口", "time_of_day": "夜", "summary": ""},
    ).json()["data"]
    for order, who, text in ((1, "林夏", "还有别的版本吗？"), (2, "店主", "最后一本。")):
        client.post(
            f"/api/v1/script-scenes/{first['id']}/dialogues",
            headers=admin["headers"],
            json={"order_number": order, "character_name": who, "content": text},
        )
    client.post(
        f"/api/v1/script-scenes/{second['id']}/dialogues",
        headers=admin["headers"],
        json={"order_number": 1, "character_name": "林夏", "content": "我买了。"},
    )
    return {"episode": episode, "script": script, "version": version, "first": first}


def test_legacy_version_is_reported_as_not_migrated_yet(client, admin, db_session) -> None:
    project = _project(client, admin)
    _legacy_version(client, admin, project["record_id"])

    report = migration.compare_versions(db_session, project_id=uuid.UUID(project["record_id"]))
    assert len(report) == 1
    row = report[0]
    assert row["legacyBlocks"] == 4
    assert row["blocks"] == 0
    assert row["matched"] is False
    assert "尚未搬迁" in row["note"]


def test_backfill_rebuilds_legacy_content_block_by_block(client, admin, db_session) -> None:
    project = _project(client, admin)
    legacy = _legacy_version(client, admin, project["record_id"])
    project_id = uuid.UUID(project["record_id"])

    result = migration.backfill_missing_blocks(db_session, project_id=project_id)
    db_session.commit()

    assert result == {"versions": 1, "blocks": 4, "skipped": 0}
    report = migration.compare_versions(db_session, project_id=project_id)
    assert report[0]["matched"] is True
    assert report[0]["blocks"] == 4

    blocks = client.get(
        f"/api/v1/script-versions/{legacy['version']['id']}/blocks",
        headers=admin["headers"],
    ).json()["data"]
    assert [row["block_type"] for row in blocks] == ["动作", "对白", "对白", "对白"]
    assert [row["content"] for row in blocks] == [
        "雨夜入店。",
        "还有别的版本吗？",
        "最后一本。",
        "我买了。",
    ]
    assert blocks[1]["speaker"] == "林夏"

    versions = client.get(
        f"/api/v1/scripts/{legacy['script']['id']}/versions", headers=admin["headers"]
    ).json()["data"]
    assert "林夏：还有别的版本吗？" in versions[0]["content"]


def test_backfill_is_repeatable_and_skips_done_versions(client, admin, db_session) -> None:
    project = _project(client, admin)
    _legacy_version(client, admin, project["record_id"])
    project_id = uuid.UUID(project["record_id"])

    first = migration.backfill_missing_blocks(db_session, project_id=project_id)
    db_session.commit()
    second = migration.backfill_missing_blocks(db_session, project_id=project_id)
    db_session.commit()

    assert first["versions"] == 1
    assert second == {"versions": 0, "blocks": 0, "skipped": 1}
    report = migration.compare_versions(db_session, project_id=project_id)
    assert report[0]["blocks"] == 4
    assert report[0]["matched"] is True


def test_backfill_does_not_touch_versions_edited_in_the_workbench(
    client, admin, db_session
) -> None:
    """工作台里改过的正文不能被补搬逻辑覆盖：已有段落的版本一律跳过。"""
    project = _project(client, admin)
    legacy = _legacy_version(client, admin, project["record_id"])
    project_id = uuid.UUID(project["record_id"])
    saved = client.post(
        f"/api/v1/script-versions/{legacy['version']['id']}/blocks",
        headers=admin["headers"],
        json={"blocks": [{"block_type": "动作", "content": "工作台里重写的第一场"}]},
    )
    assert saved.status_code == 201, saved.text
    new_version_id = saved.json()["data"]["version"]["id"]

    result = migration.backfill_missing_blocks(db_session, project_id=project_id)
    db_session.commit()

    # 旧版本补搬，工作台新版本保持原样。
    assert result["versions"] == 1
    edited = client.get(
        f"/api/v1/script-versions/{new_version_id}/blocks", headers=admin["headers"]
    ).json()["data"]
    assert [row["content"] for row in edited] == ["工作台里重写的第一场"]


def test_compare_points_at_the_block_that_differs(client, admin, db_session) -> None:
    project = _project(client, admin)
    legacy = _legacy_version(client, admin, project["record_id"])
    project_id = uuid.UUID(project["record_id"])
    migration.backfill_missing_blocks(db_session, project_id=project_id)
    db_session.commit()

    from sqlalchemy import update

    from app.domains.creation.models import ScriptBlock

    db_session.execute(
        update(ScriptBlock)
        .where(
            ScriptBlock.script_version_id == uuid.UUID(legacy["version"]["id"]),
            ScriptBlock.block_number == 2,
        )
        .values(content="被改过的台词")
    )
    db_session.commit()

    report = migration.compare_versions(db_session, project_id=project_id)
    assert report[0]["matched"] is False
    assert "第 2 段" in report[0]["note"]
    assert "被改过的台词" in report[0]["note"]
