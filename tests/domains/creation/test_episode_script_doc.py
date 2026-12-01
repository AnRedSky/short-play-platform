"""S3·SCR-14：按集整篇正文档次的读写往返。

工作台要按场铺开编辑器，就必须一次拿到「场次骨架 + 归属该场的段落」；保存时把场次一起
交上去，场次随段落克隆进新版本，读回才不会指向上一版的场次行。
"""

import uuid


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"ed-{uuid.uuid4().hex[:6]}", "title": "整篇读写验收"},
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


def _read(client, admin, episode_id: str) -> dict:
    response = client.get(
        f"/api/v1/episodes/{episode_id}/script-blocks", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _save(client, admin, episode_id: str, payload: dict):
    return client.post(
        f"/api/v1/episodes/{episode_id}/script-blocks",
        headers=admin["headers"],
        json=payload,
    )


SCENES = [
    {
        "scene_number": 1,
        "location": "旧书店",
        "time_of_day": "夜",
        "summary": "林夏夜访",
    },
    {
        "scene_number": 2,
        "location": "街口",
        "time_of_day": "夜",
        "summary": "",
    },
]

BLOCKS = [
    {"block_type": "动作", "content": "雨夜，林夏冲进旧书店。", "scene_number": 1},
    {"block_type": "对白", "speaker": "林夏", "content": "还有别的版本吗？", "scene_number": 1},
    {"block_type": "对白", "speaker": "店主", "content": "最后一本。", "scene_number": 1},
    {"block_type": "转场", "content": "切至街口", "scene_number": 2},
]


def test_episode_without_script_reads_back_empty(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])

    data = _read(client, admin, episode["id"])
    assert data["version_id"] is None
    assert data["scenes"] == []
    assert data["unbound_blocks"] == []


def test_scene_skeleton_survives_a_save_and_read_round_trip(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])

    saved = _save(client, admin, episode["id"], {"scenes": SCENES, "blocks": BLOCKS})
    assert saved.status_code == 201, saved.text
    assert saved.json()["data"]["merge"]["blocks"] == 4

    data = _read(client, admin, episode["id"])
    assert [scene["scene_number"] for scene in data["scenes"]] == [1, 2]
    assert data["scenes"][0]["location"] == "旧书店"
    assert data["scenes"][0]["summary"] == "林夏夜访"
    assert [row["content"] for row in data["scenes"][0]["blocks"]] == [
        "雨夜，林夏冲进旧书店。",
        "还有别的版本吗？",
        "最后一本。",
    ]
    assert data["scenes"][0]["blocks"][1]["speaker"] == "林夏"
    assert [row["block_type"] for row in data["scenes"][1]["blocks"]] == ["转场"]


def test_second_save_keeps_scene_binding_in_the_new_version(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    first = _save(client, admin, episode["id"], {"scenes": SCENES, "blocks": BLOCKS})
    assert first.status_code == 201, first.text

    edited = [dict(row) for row in BLOCKS]
    edited[0]["content"] = "雨夜，林夏浑身是水地冲进旧书店。"
    second = _save(client, admin, episode["id"], {"scenes": SCENES, "blocks": edited})
    assert second.status_code == 201, second.text

    data = _read(client, admin, episode["id"])
    assert data["version_number"] == 2
    assert data["scenes"][0]["blocks"][0]["content"] == "雨夜，林夏浑身是水地冲进旧书店。"
    assert data["scenes"][0]["blocks"][0]["script_version_id"] == data["version_id"]


def test_blocks_without_scene_number_land_in_unbound(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])

    saved = _save(
        client,
        admin,
        episode["id"],
        {"blocks": [{"block_type": "说明", "content": "本集为试播集"}]},
    )
    assert saved.status_code == 201, saved.text

    data = _read(client, admin, episode["id"])
    assert data["scenes"] == []
    assert [row["content"] for row in data["unbound_blocks"]] == ["本集为试播集"]


def test_duplicate_scene_number_is_rejected(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    duplicated = [SCENES[0], {**SCENES[1], "scene_number": 1}]

    response = _save(client, admin, episode["id"], {"scenes": duplicated, "blocks": BLOCKS})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_block_pointing_at_unknown_scene_number_is_rejected(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    blocks = [{"block_type": "动作", "content": "走位", "scene_number": 9}]

    response = _save(client, admin, episode["id"], {"scenes": SCENES, "blocks": blocks})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["details"]["scene_number"] == 9


def test_blank_episode_save_is_rejected(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])

    response = _save(client, admin, episode["id"], {"scenes": SCENES, "blocks": []})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

