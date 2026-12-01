"""S3·SCR-18：提交审核前的待处理项清单。

清单要能把「谁没写清、哪场空白、整集会不会超时」摆出来，每项都带定位；清单非空时
审核接口必须拦下，改完再来，避免问题随审稿流到下游。
"""

import uuid

from app.domains.creation.pending import EPISODE_SECONDS_LIMIT, estimate_seconds


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"pd-{uuid.uuid4().hex[:6]}", "title": "待处理项验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _episode(client, admin, project_id: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集", "synopsis": ""},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _script(client, admin, episode_id: str) -> dict:
    response = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        headers=admin["headers"],
        json={"title": "第一集正文"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _version(client, admin, script_id: str) -> dict:
    response = client.post(
        f"/api/v1/scripts/{script_id}/versions",
        headers=admin["headers"],
        json={"content": ""},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _scene(client, admin, version_id: str, number: int, summary: str = "") -> dict:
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


def _save(client, admin, version_id: str, blocks: list[dict]):
    return client.post(
        f"/api/v1/script-versions/{version_id}/blocks",
        headers=admin["headers"],
        json={"blocks": blocks},
    )


def _pending(client, admin, version_id: str) -> dict:
    response = client.get(
        f"/api/v1/script-versions/{version_id}/pending-items", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _base(client, admin) -> tuple[dict, dict]:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    script = _script(client, admin, episode["id"])
    return project, _version(client, admin, script["id"])


def test_clean_version_has_no_pending_items(client, admin) -> None:
    _, version = _base(client, admin)
    saved = _save(
        client, admin, version["id"], [{"block_type": "动作", "content": "雨夜，旧书店。"}]
    )
    assert saved.status_code == 201, saved.text

    data = _pending(client, admin, saved.json()["data"]["version"]["id"])
    assert data["items"] == []
    assert data["total"] == 0
    assert data["blocking"] is False


def test_dialogue_without_speaker_is_listed_with_locating_info(client, admin) -> None:
    _, version = _base(client, admin)
    scene = _scene(client, admin, version["id"], 1)
    saved = _save(
        client,
        admin,
        version["id"],
        [
            {"block_type": "动作", "content": "她推门进来。", "scene_id": scene["id"]},
            {"block_type": "对白", "content": "还有别的版本吗？", "scene_id": scene["id"]},
        ],
    )
    assert saved.status_code == 201, saved.text

    data = _pending(client, admin, saved.json()["data"]["version"]["id"])
    assert data["total"] == 1
    item = data["items"][0]
    assert item["code"] == "DIALOGUE_WITHOUT_SPEAKER"
    assert item["title"] == "对白未绑定人物"
    assert item["target"]["block_number"] == 2
    assert item["target"]["scene_number"] == 1
    assert item["target"]["scene_id"] == scene["id"]
    assert data["counts"] == {"DIALOGUE_WITHOUT_SPEAKER": 1}


def test_empty_scene_is_listed_but_scene_with_summary_is_not(client, admin) -> None:
    _, version = _base(client, admin)
    _scene(client, admin, version["id"], 1, "林夏夜访旧书店")
    _scene(client, admin, version["id"], 2)

    data = _pending(client, admin, version["id"])
    assert [item["code"] for item in data["items"]] == ["EMPTY_SCENE"]
    assert data["items"][0]["target"]["scene_number"] == 2


def test_over_duration_is_reported_with_estimate(client, admin) -> None:
    _, version = _base(client, admin)
    chunk = "这是一段很长的动作描写。" * 60
    assert len(chunk) < 5000
    saved = _save(
        client,
        admin,
        version["id"],
        [{"block_type": "动作", "content": chunk} for _ in range(10)],
    )
    assert saved.status_code == 201, saved.text

    data = _pending(client, admin, saved.json()["data"]["version"]["id"])
    codes = [item["code"] for item in data["items"]]
    assert "OVER_DURATION" in codes
    item = next(row for row in data["items"] if row["code"] == "OVER_DURATION")
    assert item["target"]["estimated_seconds"] > EPISODE_SECONDS_LIMIT
    assert str(EPISODE_SECONDS_LIMIT) in item["detail"]


def test_review_is_blocked_while_pending_items_remain(client, admin) -> None:
    project, version = _base(client, admin)
    saved = _save(client, admin, version["id"], [{"block_type": "对白", "content": "有人在吗？"}])
    assert saved.status_code == 201, saved.text
    reviewed = saved.json()["data"]["version"]["id"]
    _move_to_review(client, admin, project["record_id"])

    response = client.post(
        f"/api/v1/script-versions/{reviewed}/reviews",
        headers=admin["headers"],
        json={"decision": "approve", "reason": "看过了"},
    )
    assert response.status_code == 409, response.text
    error = response.json()["error"]
    assert error["code"] == "SCRIPT_PENDING_ITEMS"
    assert error["details"]["total"] == 1
    assert error["details"]["items"][0]["code"] == "DIALOGUE_WITHOUT_SPEAKER"


def test_reject_is_still_allowed_with_pending_items(client, admin) -> None:
    project, version = _base(client, admin)
    saved = _save(client, admin, version["id"], [{"block_type": "对白", "content": "有人在吗？"}])
    assert saved.status_code == 201, saved.text
    reviewed = saved.json()["data"]["version"]["id"]
    _move_to_review(client, admin, project["record_id"])

    response = client.post(
        f"/api/v1/script-versions/{reviewed}/reviews",
        headers=admin["headers"],
        json={"decision": "reject", "reason": "对白没有写人"},
    )
    assert response.status_code == 201, response.text


def test_approve_passes_once_pending_items_are_cleared(client, admin) -> None:
    project, version = _base(client, admin)
    saved = _save(
        client,
        admin,
        version["id"],
        [{"block_type": "对白", "speaker": "林夏", "content": "还有别的版本吗？"}],
    )
    assert saved.status_code == 201, saved.text
    reviewed = saved.json()["data"]["version"]["id"]
    _move_to_review(client, admin, project["record_id"])

    response = client.post(
        f"/api/v1/script-versions/{reviewed}/reviews",
        headers=admin["headers"],
        json={"decision": "approve", "reason": "可以开拍"},
    )
    assert response.status_code == 201, response.text


def test_estimate_seconds_follows_block_type() -> None:
    assert estimate_seconds("", block_type="对白") == 0
    assert estimate_seconds("你好", block_type="对白") == 1
    assert estimate_seconds("四十五个字" * 5, block_type="对白") > estimate_seconds(
        "四十五个字" * 5, block_type="动作"
    )


def _move_to_review(client, admin, project_id: str) -> None:
    """把项目推到待剧本审核状态，走真实状态机而不是直接改库。"""
    for action in ("start", "confirmBrief", "submitScript"):
        response = client.post(
            f"/api/v1/projects/{project_id}/transitions",
            headers=admin["headers"],
            json={"action": action, "reason": "推进到剧本审核"},
        )
        assert response.status_code == 200, response.text

