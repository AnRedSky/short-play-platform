"""S3·SCR-17 与 S6·AUD-08：字幕字条逐句校对，且字幕必须出自台词。

字幕不是另写一份文本：每一句都指向本集某一版正文里的对白段落，校对可以改字，但改不掉
出处；台词再出版本后，旧字幕如实标记过期；逐句改动可另存新版本，旧版本与其字条原样保留。
"""

import uuid


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"sub-{uuid.uuid4().hex[:6]}", "title": "字幕同源验收", "episodes": 1},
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
                {
                    "scene_number": 1,
                    "location": "旧城邮局",
                    "time_of_day": "夜",
                    "summary": "林夏夜访邮局",
                }
            ],
            "blocks": blocks,
        },
    )


def _blocks(second_line: str = "可它写的是你的名字。"):
    return [
        {
            "block_type": "动作",
            "speaker": "",
            "content": "雨夜，邮局挂钟停在三点整。",
            "scene_number": 1,
        },
        {
            "block_type": "对白",
            "speaker": "林夏",
            "content": "这封信不是我写的。",
            "scene_number": 1,
        },
        {"block_type": "对白", "speaker": "周屿", "content": second_line, "scene_number": 1},
    ]


def _generate(client, admin, episode_id: str):
    return client.post(
        f"/api/v1/episodes/{episode_id}/subtitle-tracks",
        headers=admin["headers"],
        json={},
    )


def _detail(client, admin, track_id: str) -> dict:
    response = client.get(f"/api/v1/subtitle-tracks/{track_id}", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_subtitle_lines_come_from_dialogue_blocks_only(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    saved = _save_script(client, admin, episode["id"], _blocks())
    assert saved.status_code in (200, 201), saved.text

    created = _generate(client, admin, episode["id"])
    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["track"]["version"] == "v1"
    assert data["track"]["line_count"] == 2
    assert data["stale"] is False
    # 动作段落不进字幕，两条对白按版本内段落顺序编号。
    assert [line["text"] for line in data["lines"]] == [
        "这封信不是我写的。",
        "可它写的是你的名字。",
    ]
    assert [line["source_block_number"] for line in data["lines"]] == [2, 3]
    assert [line["speaker"] for line in data["lines"]] == ["林夏", "周屿"]
    assert all(line["source_text"] == line["text"] for line in data["lines"])
    assert all(line["text_changed"] is False for line in data["lines"])


def test_subtitle_is_marked_stale_after_script_gets_new_version(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _save_script(client, admin, episode["id"], _blocks())
    track_id = _generate(client, admin, episode["id"]).json()["data"]["track"]["id"]

    changed = _save_script(
        client, admin, episode["id"], _blocks(second_line="可它偏偏写的是你的名字。")
    )
    assert changed.status_code in (200, 201), changed.text

    detail = _detail(client, admin, track_id)
    assert detail["stale"] is True
    assert detail["track"]["source_script_version_number"] == 1
    assert detail["latest_script_version_number"] == 2
    assert "第 2 版" in detail["stale_reason"]


def test_line_edit_keeps_source_and_rejects_empty_or_reversed_time(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _save_script(client, admin, episode["id"], _blocks())
    track_id = _generate(client, admin, episode["id"]).json()["data"]["track"]["id"]

    edited = client.patch(
        f"/api/v1/subtitle-tracks/{track_id}/lines/1",
        headers=admin["headers"],
        json={"text": "这封信不是我写的！", "start_ms": 1200, "end_ms": 3600},
    )
    assert edited.status_code == 200, edited.text
    line = edited.json()["data"]["lines"][0]
    assert line["text"] == "这封信不是我写的！"
    assert line["source_text"] == "这封信不是我写的。"
    assert line["text_changed"] is True
    assert (line["start_ms"], line["end_ms"]) == (1200, 3600)
    assert line["revision"] == 2

    empty = client.patch(
        f"/api/v1/subtitle-tracks/{track_id}/lines/1",
        headers=admin["headers"],
        json={"text": "   "},
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "SUBTITLE_TEXT_REQUIRED"

    reversed_time = client.patch(
        f"/api/v1/subtitle-tracks/{track_id}/lines/1",
        headers=admin["headers"],
        json={"start_ms": 5000, "end_ms": 1000},
    )
    assert reversed_time.status_code == 422
    assert reversed_time.json()["error"]["code"] == "SUBTITLE_TIME_INVALID"

    missing = client.patch(
        f"/api/v1/subtitle-tracks/{track_id}/lines/99",
        headers=admin["headers"],
        json={"text": "无出处"},
    )
    assert missing.status_code == 404


def test_snapshot_keeps_old_version_and_lines(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _save_script(client, admin, episode["id"], _blocks())
    track_id = _generate(client, admin, episode["id"]).json()["data"]["track"]["id"]
    client.patch(
        f"/api/v1/subtitle-tracks/{track_id}/lines/1",
        headers=admin["headers"],
        json={"text": "这封信不是我写的！"},
    )

    snapshot = client.post(
        f"/api/v1/subtitle-tracks/{track_id}/versions", headers=admin["headers"]
    )
    assert snapshot.status_code == 201, snapshot.text
    copy = snapshot.json()["data"]
    assert copy["track"]["version"] == "v2"
    assert copy["track"]["line_count"] == 2
    assert copy["lines"][0]["text"] == "这封信不是我写的！"

    old = _detail(client, admin, track_id)
    assert old["track"]["version"] == "v1"
    assert old["lines"][0]["text"] == "这封信不是我写的！"


def test_subtitle_generation_requires_dialogue_source(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    no_script = _generate(client, admin, episode["id"])
    assert no_script.status_code == 422
    assert no_script.json()["error"]["code"] == "SUBTITLE_SOURCE_REQUIRED"

    action_only = _save_script(
        client,
        admin,
        episode["id"],
        [{"block_type": "动作", "speaker": "", "content": "只有动作。", "scene_number": 1}],
    )
    assert action_only.status_code in (200, 201), action_only.text
    no_dialogue = _generate(client, admin, episode["id"])
    assert no_dialogue.status_code == 422
    assert no_dialogue.json()["error"]["code"] == "SUBTITLE_SOURCE_REQUIRED"
