"""S4·WSP-07：配音阶段聚合一次读完，试听与重配都按同一份对白清单定位。

对白取自本集最新剧本版本的对白段落；音色档案缺位即视为阻塞；字幕轨带上过期判定
与逐句字条，页面据同一份响应就能渲染试听、重配与校对三件事。
"""

import uuid


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"vo-{uuid.uuid4().hex[:6]}", "title": "配音阶段验收", "episodes": 1},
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


def _save_script(client, admin, episode_id: str):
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
            "blocks": [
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
                {
                    "block_type": "对白",
                    "speaker": "周屿",
                    "content": "可它写的是你的名字。",
                    "scene_number": 1,
                },
            ],
        },
    )


def _stage(client, admin, project_id: str, episode_number: int = 1):
    return client.get(
        f"/api/v1/projects/{project_id}/episodes/{episode_number}/voice-stage",
        headers=admin["headers"],
    )


def test_voice_stage_lists_dialogue_from_latest_script_only(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"]).status_code in (200, 201)

    response = _stage(client, admin, project["record_id"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["script_version_number"] == 1
    assert [row["speaker"] for row in data["dialogues"]] == ["林夏", "周屿"]
    assert [row["ref"] for row in data["dialogues"]] == ["E01-B02", "E01-B03"]
    assert data["summary"] == {"dialogues": 2, "voiced": 0, "failed": 2}
    assert data["subtitle"] is None


def test_missing_voice_profile_blocks_and_profile_clears_it(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"]).status_code in (200, 201)

    blocked = _stage(client, admin, project["record_id"]).json()["data"]
    assert [row["code"] for row in blocked["blockers"]] == [
        "VOICE_PROFILE_REQUIRED",
        "VOICE_PROFILE_REQUIRED",
    ]

    created = client.post(
        "/api/v1/voice-profiles",
        headers=admin["headers"],
        json={
            "project": project["id"],
            "character_name": "林夏",
            "language": "普通话",
            "timbre": "清冷女声",
            "rights_note": "自有音色",
            "rights_expires_on": "2099-12-31",
        },
    )
    assert created.status_code == 201, created.text

    after = _stage(client, admin, project["record_id"]).json()["data"]
    lin = after["dialogues"][0]
    assert lin["voice_profile"]["timbre"] == "清冷女声"
    assert lin["voice_profile"]["rights_blocked"] is False
    # 另一个人物仍缺档案，阻塞只按缺失的那一句记账。
    assert [row["ref"] for row in after["blockers"]] == ["E01-B03"]
    assert after["summary"]["failed"] == 1


def test_voice_stage_carries_subtitle_lines_and_stale_flag(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    assert _save_script(client, admin, episode["id"]).status_code in (200, 201)
    created = client.post(
        f"/api/v1/episodes/{episode['id']}/subtitle-tracks",
        headers=admin["headers"],
        json={},
    )
    assert created.status_code == 201, created.text

    data = _stage(client, admin, project["record_id"]).json()["data"]
    assert data["subtitle"]["version"] == "v1"
    assert data["subtitle"]["stale"] is False
    assert [line["text"] for line in data["subtitle"]["lines"]] == [
        "这封信不是我写的。",
        "可它写的是你的名字。",
    ]


def test_voice_stage_rejects_unknown_episode(client, admin) -> None:
    project = _project(client, admin)
    _episode(client, admin, project["record_id"])
    missing = _stage(client, admin, project["record_id"], episode_number=9)
    assert missing.status_code == 404
