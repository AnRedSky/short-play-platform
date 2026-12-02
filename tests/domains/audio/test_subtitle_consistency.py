"""S6·AUD-09 验收：字幕与台词逐句比对，过期可查差异并一键重生成。"""

import uuid


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"aud9-{uuid.uuid4().hex[:6]}", "title": "字幕一致性验收", "episodes": 1},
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


def _save_script(client, admin, episode_id: str, blocks: list[dict]):
    return client.post(
        f"/api/v1/episodes/{episode_id}/script-blocks",
        headers=admin["headers"],
        json={
            "scenes": [
                {"scene_number": 1, "location": "旧城邮局", "time_of_day": "夜", "summary": ""}
            ],
            "blocks": blocks,
        },
    )


def _action() -> dict:
    return {
        "block_type": "动作",
        "speaker": "",
        "content": "雨夜，邮局挂钟停在三点整。",
        "scene_number": 1,
    }


def _dialogue(speaker: str, content: str, scene: int = 1) -> dict:
    return {"block_type": "对白", "speaker": speaker, "content": content, "scene_number": scene}


def _first_blocks() -> list[dict]:
    return [
        _action(),
        _dialogue("林夏", "这封信不是我写的。"),
        _dialogue("周屿", "可它写的是你的名字。"),
    ]


def _second_blocks() -> list[dict]:
    """第二版：第一句保留，第二句改写，末尾新增一句。"""
    return [
        _action(),
        _dialogue("林夏", "这封信不是我写的。"),
        _dialogue("周屿", "柜台下面还有一封。"),
        _dialogue("林夏", "谁放的？"),
    ]


def _generate(client, admin, episode_id: str) -> dict:
    created = client.post(
        f"/api/v1/episodes/{episode_id}/subtitle-tracks",
        headers=admin["headers"],
        json={},
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]


def _diff(client, admin, track_id: str) -> dict:
    response = client.get(f"/api/v1/subtitle-tracks/{track_id}/diff", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_diff_is_all_same_when_script_has_no_new_version(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], _first_blocks()).status_code in (200, 201)
    track_id = _generate(client, admin, episode["id"])["track"]["id"]

    diff = _diff(client, admin, track_id)
    assert diff["stale"] is False
    assert diff["changed"] == 0
    assert diff["summary"] == {"新增": 0, "删除": 0, "改写": 0, "一致": 2}
    assert [item["kind"] for item in diff["items"]] == ["一致", "一致"]


def test_diff_names_changed_added_and_kept_lines(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], _first_blocks()).status_code in (200, 201)
    track_id = _generate(client, admin, episode["id"])["track"]["id"]
    assert (
        _save_script(client, admin, episode["id"], _second_blocks()).status_code in (200, 201)
    )

    diff = _diff(client, admin, track_id)
    assert diff["stale"] is True
    assert diff["latest_script_version_number"] == 2
    assert diff["summary"] == {"新增": 1, "删除": 0, "改写": 1, "一致": 1}
    assert diff["changed"] == 2
    kinds = {item["kind"]: item for item in diff["items"]}
    assert kinds["改写"]["old_text"] == "可它写的是你的名字。"
    assert kinds["改写"]["new_text"] == "柜台下面还有一封。"
    assert kinds["新增"]["new_text"] == "谁放的？"
    assert kinds["一致"]["old_text"] == "这封信不是我写的。"


def test_diff_marks_line_removed_from_script(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], _first_blocks()).status_code in (200, 201)
    track_id = _generate(client, admin, episode["id"])["track"]["id"]
    kept_only = [_action(), _dialogue("林夏", "这封信不是我写的。")]
    assert _save_script(client, admin, episode["id"], kept_only).status_code in (200, 201)

    diff = _diff(client, admin, track_id)
    assert diff["summary"] == {"新增": 0, "删除": 1, "改写": 0, "一致": 1}
    removed = next(item for item in diff["items"] if item["kind"] == "删除")
    assert removed["old_text"] == "可它写的是你的名字。"
    assert removed["new_text"] == ""


def test_regenerate_creates_new_track_and_inherits_timeline(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], _first_blocks()).status_code in (200, 201)
    track_id = _generate(client, admin, episode["id"])["track"]["id"]
    timed = client.patch(
        f"/api/v1/subtitle-tracks/{track_id}/lines/1",
        headers=admin["headers"],
        json={"start_ms": 1200, "end_ms": 3600},
    )
    assert timed.status_code == 200, timed.text
    assert (
        _save_script(client, admin, episode["id"], _second_blocks()).status_code in (200, 201)
    )

    response = client.post(
        f"/api/v1/subtitle-tracks/{track_id}/regenerate", headers=admin["headers"]
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["inherited"] == 1
    fresh = data["track"]
    assert fresh["track"]["version"] == "v2"
    assert fresh["stale"] is False
    assert [line["text"] for line in fresh["lines"]] == [
        "这封信不是我写的。",
        "柜台下面还有一封。",
        "谁放的？",
    ]
    assert (fresh["lines"][0]["start_ms"], fresh["lines"][0]["end_ms"]) == (1200, 3600)
    assert fresh["lines"][1]["start_ms"] == 0

    old = client.get(f"/api/v1/subtitle-tracks/{track_id}", headers=admin["headers"]).json()["data"]
    assert old["track"]["version"] == "v1"
    assert old["track"]["line_count"] == 2
    assert old["stale"] is True


def test_regenerate_refuses_when_subtitle_matches_current_script(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"], _first_blocks()).status_code in (200, 201)
    track_id = _generate(client, admin, episode["id"])["track"]["id"]

    response = client.post(
        f"/api/v1/subtitle-tracks/{track_id}/regenerate", headers=admin["headers"]
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "SUBTITLE_SOURCE_FRESH"
