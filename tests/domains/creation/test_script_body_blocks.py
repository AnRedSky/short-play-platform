"""S3·SCR-12：剧本正文段落模型与整理口径。

段落是正文的最小可编辑单元：类型固定五类、编号在版本内连续、场次只作归属，
段落级并发基线 ``revision`` 落在每一段上。存量只有场次概述与对白时，整理规则把
概述放在该场最前，空概述不留空段。
"""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.domains.creation.models import SCRIPT_BLOCK_TYPES, ScriptBlock
from app.domains.creation.script_body import legacy_block_rows


def _version_ready(client, admin) -> dict:
    project = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"sb-{uuid.uuid4().hex[:6]}", "title": "正文段落验收"},
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["data"]["record_id"]
    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集", "synopsis": ""},
    )
    assert episode.status_code == 201, episode.text
    script = client.post(
        f"/api/v1/episodes/{episode.json()['data']['id']}/scripts",
        headers=admin["headers"],
        json={"title": "第一集正文"},
    )
    assert script.status_code == 201, script.text
    version = client.post(
        f"/api/v1/scripts/{script.json()['data']['id']}/versions",
        headers=admin["headers"],
        json={"content": "第一场 旧书店 夜 内\n林夏：还有别的版本吗？"},
    )
    assert version.status_code == 201, version.text
    return version.json()["data"]


def _scene(client, admin, version_id: str, number: int, summary: str) -> dict:
    response = client.post(
        f"/api/v1/script-versions/{version_id}/scenes",
        headers=admin["headers"],
        json={
            "scene_number": number,
            "location": "旧书店",
            "time_of_day": "夜",
            "summary": summary,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _dialogue(client, admin, scene_id: str, order: int, who: str, content: str) -> dict:
    response = client.post(
        f"/api/v1/script-scenes/{scene_id}/dialogues",
        headers=admin["headers"],
        json={"order_number": order, "character_name": who, "content": content},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_block_types_are_fixed() -> None:
    assert SCRIPT_BLOCK_TYPES == ("动作", "对白", "旁白", "转场", "说明")


def test_legacy_rows_put_scene_summary_before_its_dialogues() -> None:
    scenes = [
        {"id": "s1", "scene_number": 1, "summary": "雨夜，林夏冲进旧书店。"},
        {"id": "s2", "scene_number": 2, "summary": ""},
    ]
    dialogues = [
        {
            "script_scene_id": "s2",
            "order_number": 1,
            "character_name": "林夏",
            "content": "我买了。",
        },
        {
            "script_scene_id": "s1",
            "order_number": 2,
            "character_name": "店主",
            "content": "最后一本。",
        },
        {
            "script_scene_id": "s1",
            "order_number": 1,
            "character_name": "林夏",
            "content": "还有吗？",
        },
    ]

    rows = legacy_block_rows(scenes, dialogues)

    assert [row["block_number"] for row in rows] == [1, 2, 3, 4]
    assert [row["block_type"] for row in rows] == ["动作", "对白", "对白", "对白"]
    assert [row["content"] for row in rows] == [
        "雨夜，林夏冲进旧书店。",
        "还有吗？",
        "最后一本。",
        "我买了。",
    ]
    assert rows[0]["speaker"] == ""
    assert [row["script_scene_id"] for row in rows[1:]] == ["s1", "s1", "s2"]


def test_block_rows_without_any_source_produce_nothing() -> None:
    assert legacy_block_rows([], []) == []


def test_blocks_are_stored_per_version_with_continuous_numbers(client, admin, db_session) -> None:
    version = _version_ready(client, admin)
    scene_one = _scene(client, admin, version["id"], 1, "旧书店，雨夜。")
    scene_two = _scene(client, admin, version["id"], 2, "")

    db_session.add_all(
        [
            ScriptBlock(
                script_version_id=uuid.UUID(version["id"]),
                script_scene_id=uuid.UUID(scene_one["id"]),
                block_number=1,
                block_type="动作",
                content="旧书店，雨夜。",
            ),
            ScriptBlock(
                script_version_id=uuid.UUID(version["id"]),
                script_scene_id=uuid.UUID(scene_two["id"]),
                block_number=2,
                block_type="对白",
                speaker="林夏",
                content="我买了。",
            ),
        ]
    )
    db_session.commit()

    stored = db_session.scalars(
        select(ScriptBlock)
        .where(ScriptBlock.script_version_id == uuid.UUID(version["id"]))
        .order_by(ScriptBlock.block_number)
    ).all()
    assert [row.block_type for row in stored] == ["动作", "对白"]
    assert [row.revision for row in stored] == [1, 1]
    assert stored[1].speaker == "林夏"


def test_same_block_number_twice_in_one_version_is_rejected(client, admin, db_session) -> None:
    version = _version_ready(client, admin)
    scene = _scene(client, admin, version["id"], 1, "旧书店，雨夜。")
    shared = {
        "script_version_id": uuid.UUID(version["id"]),
        "script_scene_id": uuid.UUID(scene["id"]),
        "block_number": 1,
        "content": "重复编号",
    }
    db_session.add_all([ScriptBlock(**shared), ScriptBlock(**shared)])
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_deleting_a_scene_takes_its_blocks_with_it(client, admin, db_session) -> None:
    version = _version_ready(client, admin)
    scene = _scene(client, admin, version["id"], 1, "旧书店，雨夜。")
    block = ScriptBlock(
        script_version_id=uuid.UUID(version["id"]),
        script_scene_id=uuid.UUID(scene["id"]),
        block_number=1,
        block_type="动作",
        content="旧书店，雨夜。",
    )
    db_session.add(block)
    db_session.commit()

    from app.domains.creation.models import ScriptScene

    db_session.execute(
        ScriptScene.__table__.delete().where(ScriptScene.id == uuid.UUID(scene["id"]))
    )
    db_session.commit()

    remaining = db_session.scalar(
        select(func.count()).select_from(ScriptBlock).where(
            ScriptBlock.script_version_id == uuid.UUID(version["id"])
        )
    )
    assert remaining == 0


def test_block_may_exist_without_scene(client, admin, db_session) -> None:
    version = _version_ready(client, admin)
    db_session.add(
        ScriptBlock(
            script_version_id=uuid.UUID(version["id"]),
            block_number=1,
            block_type="旁白",
            content="未归场的旁白段。",
        )
    )
    db_session.commit()

    row = db_session.scalar(
        select(ScriptBlock).where(ScriptBlock.script_version_id == uuid.UUID(version["id"]))
    )
    assert row is not None
    assert row.script_scene_id is None
