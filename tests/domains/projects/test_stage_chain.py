"""S6·PRJ-06 验收：项目阶段链七段口径在服务端唯一维护，两端同序同判定。"""

import uuid

from app.domains.projects.state_machine import (
    PROJECT_STAGES,
    PROJECT_STATUSES,
    STAGE_KEYS,
    STAGE_NAMES,
    STATUS_STAGE_KEY,
    stage_index_of,
    stage_key_of,
    stage_name_of,
)


def _create(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"stg-{uuid.uuid4().hex[:6]}",
            "name": "阶段口径试点",
            "episodes": 1,
            "ratio": "9:16",
            "duration": "90 秒",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_stage_sequence_matches_the_plan() -> None:
    """七段顺序是方案 3.3 的归一次序：素材设定与分镜设计同归导演规划。"""
    assert [name for _, name in PROJECT_STAGES] == [
        "剧本创作",
        "导演规划",
        "视频生产",
        "音频字幕",
        "后期合成",
        "质量检测",
        "终审交付",
    ]
    assert STAGE_KEYS == ("script", "plan", "video", "audio", "post", "qc", "delivery")
    assert STAGE_NAMES["audio"] == "音频字幕"
    # 音频字幕排在后期合成之前：旧前端把两者顺序排反，导致进度条错位。
    assert STAGE_KEYS.index("audio") < STAGE_KEYS.index("post")


def test_every_status_maps_to_one_stage() -> None:
    assert set(STATUS_STAGE_KEY) == set(PROJECT_STATUSES)
    assert all(key in STAGE_KEYS for key in STATUS_STAGE_KEY.values())
    assert stage_key_of("待剧本审核") == "script"
    assert stage_name_of("生产准备中") == "导演规划"
    assert stage_index_of("生产中") == 2
    assert stage_index_of("后期制作中") == 4
    assert stage_index_of("已交付") == 6
    # 未知状态落回第一段，不让整条链错位。
    assert stage_key_of("旧状态") == "script"


def test_project_payload_carries_the_same_stage(client, admin, db_session) -> None:
    from app.domains.projects.models import Project

    project = _create(client, admin)
    assert project["stage"] == "剧本创作"
    assert project["stageKey"] == "script"
    assert project["stageIndex"] == 0

    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "生产中"
    db_session.commit()

    detail = client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    ).json()["data"]
    assert detail["phase"] == "视频生产"
    assert detail["stage"] == "视频生产"
    assert detail["stageKey"] == "video"
    assert detail["stageIndex"] == 2

    workflow = client.get(
        f"/api/v1/projects/{project['record_id']}/workflow", headers=admin["headers"]
    ).json()["data"]
    assert workflow["stage"] == {"key": "video", "name": "视频生产", "index": 2}
    states = [stage["state"] for stage in workflow["stages"]]
    assert states == ["done", "done", "now", "todo", "todo", "todo", "todo"]
    assert [stage["index"] for stage in workflow["stages"]] == [0, 1, 2, 3, 4, 5, 6]
    assert [stage["current"] for stage in workflow["stages"]].count(True) == 1


def test_blocked_status_marks_the_current_stage_blocked(client, admin, db_session) -> None:
    from app.domains.projects.models import Project

    project = _create(client, admin)
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "已暂停"
    db_session.commit()

    workflow = client.get(
        f"/api/v1/projects/{project['record_id']}/workflow", headers=admin["headers"]
    ).json()["data"]
    assert workflow["stage"]["name"] == "视频生产"
    assert workflow["stages"][2]["state"] == "blocked"
    assert workflow["stages"][2]["current"] is True


def test_out_of_order_transition_is_rejected_with_a_code(client, admin) -> None:
    """越序推进不给静默成功：返回明确错误码，并带上当前状态与被拒动作。"""
    project = _create(client, admin)
    for action in ("toPost", "passQc", "deliver"):
        blocked = client.post(
            f"/api/v1/projects/{project['record_id']}/transitions",
            headers=admin["headers"],
            json={"action": action},
        )
        assert blocked.status_code == 409, blocked.text
        error = blocked.json()["error"]
        assert error["code"] == "ILLEGAL_TRANSITION"
        assert error["details"] == {"status": "草稿", "action": action}

    reread = client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    ).json()["data"]
    assert reread["status"] == "草稿"


def test_status_catalog_carries_its_own_actions(client, admin) -> None:
    """状态定义表的出口动作由后端下发，前端不再留第二份状态迁移表。"""
    project = _create(client, admin)
    states = client.get(
        f"/api/v1/projects/{project['record_id']}/workflow", headers=admin["headers"]
    ).json()["data"]["states"]
    draft = next(row for row in states if row["name"] == "草稿")
    assert [action["key"] for action in draft["next"]] == ["start", "terminate"]
    assert draft["actionCount"] == 2
    assert draft["stage"] == "剧本创作"
    delivered = next(row for row in states if row["name"] == "已归档")
    assert delivered["next"] == []
    assert delivered["actionCount"] == 0
