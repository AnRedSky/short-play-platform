"""S3·SCR-13：剧本正文分段读写。

读按版本取段落；写一律生成新版本，旧版本不动；已有审核结论的版本锁定不收改稿；
按集保存时缺剧本或缺版本会自动建起，页面不必先手工建壳。
"""

import uuid


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"blk-{uuid.uuid4().hex[:6]}", "title": "正文读写验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _episode(client, admin, project_id: str, number: int = 1) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": number, "title": f"第 {number} 集", "synopsis": ""},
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


def _version(client, admin, script_id: str, content: str = "") -> dict:
    response = client.post(
        f"/api/v1/scripts/{script_id}/versions",
        headers=admin["headers"],
        json={"content": content},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _scene(client, admin, version_id: str, number: int = 1, summary: str = "") -> dict:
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


def _blocks(version_id: str, blocks: list[dict]) -> dict:
    return {"blocks": blocks, "note": "验收保存"}


def _save(client, admin, version_id: str, blocks: list[dict]):
    return client.post(
        f"/api/v1/script-versions/{version_id}/blocks",
        headers=admin["headers"],
        json=_blocks(version_id, blocks),
    )


def _read(client, admin, version_id: str) -> list[dict]:
    response = client.get(
        f"/api/v1/script-versions/{version_id}/blocks", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_fresh_version_has_no_blocks(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    version = _version(client, admin, _script(client, admin, episode["id"])["id"], "原文")

    assert _read(client, admin, version["id"]) == []


def test_save_creates_new_version_with_numbered_blocks(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    version = _version(client, admin, _script(client, admin, episode["id"])["id"], "原文")
    scene = _scene(client, admin, version["id"], 1, "雨夜，林夏冲进旧书店。")

    response = _save(
        client,
        admin,
        version["id"],
        [
            {"block_type": "动作", "content": "雨夜，林夏冲进旧书店。", "scene_id": scene["id"]},
            {
                "block_type": "对白",
                "speaker": "林夏",
                "content": "还有别的版本吗？",
                "scene_id": scene["id"],
            },
            {"block_type": "旁白", "content": "书页翻动的声音停了。", "scene_id": scene["id"]},
        ],
    )

    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["version"]["version_number"] == 2
    assert body["version"]["status"] == "draft"
    assert [row["block_number"] for row in body["blocks"]] == [1, 2, 3]
    assert [row["block_type"] for row in body["blocks"]] == ["动作", "对白", "旁白"]
    assert body["blocks"][1]["speaker"] == "林夏"
    assert [row["revision"] for row in body["blocks"]] == [1, 1, 1]
    rendered = body["version"]["content"]
    assert "第 1 场 旧书店 夜" in rendered
    assert "林夏：还有别的版本吗？" in rendered
    assert "旁白：书页翻动的声音停了。" in rendered


def test_saving_leaves_the_source_version_untouched(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    version = _version(client, admin, _script(client, admin, episode["id"])["id"], "原文正文")

    saved = _save(client, admin, version["id"], [{"block_type": "动作", "content": "第一段"}])
    assert saved.status_code == 201, saved.text

    assert _read(client, admin, version["id"]) == []
    versions = client.get(
        f"/api/v1/scripts/{version['script_id']}/versions", headers=admin["headers"]
    ).json()["data"]
    assert [row["version_number"] for row in versions] == [1, 2]
    assert versions[0]["content"] == "原文正文"


def test_episode_save_builds_script_and_version_when_missing(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"], 3)

    response = client.post(
        f"/api/v1/episodes/{episode['id']}/script-blocks",
        headers=admin["headers"],
        json={
            "blocks": [
                {"block_type": "对白", "speaker": "店主", "content": "最后一本。"},
                {"block_type": "转场", "content": "切至街口"},
            ],
            "note": "按集保存",
        },
    )

    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["episode_id"] == episode["id"]
    assert body["version"]["version_number"] == 1
    assert [row["block_type"] for row in body["blocks"]] == ["对白", "转场"]
    assert body["version"]["content"].splitlines() == ["店主：最后一本。", "【切至街口】"]


def test_reviewed_version_refuses_further_edits(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    for action in ("start", "confirmBrief", "submitScript"):
        moved = client.post(
            f"/api/v1/projects/{project_id}/transitions",
            headers=admin["headers"],
            json={"action": action},
        )
        assert moved.status_code == 200, moved.text
    episode = _episode(client, admin, project_id)
    version = _version(client, admin, _script(client, admin, episode["id"])["id"], "待审正文")

    approved = client.post(
        f"/api/v1/script-versions/{version['id']}/reviews",
        headers=admin["headers"],
        json={"decision": "approve", "reason": "正文可用"},
    )
    assert approved.status_code == 201, approved.text

    denied = _save(client, admin, version["id"], [{"block_type": "动作", "content": "偷改一段"}])
    assert denied.status_code == 409, denied.text
    error = denied.json()["error"]
    assert error["code"] == "SCRIPT_VERSION_LOCKED"
    assert error["details"]["decision"] == "approve"


def test_blank_block_is_rejected(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    version = _version(client, admin, _script(client, admin, episode["id"])["id"])

    response = _save(client, admin, version["id"], [{"block_type": "动作", "content": "   "}])
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_block_cannot_point_at_a_scene_from_another_version(client, admin) -> None:
    """跨剧本的场次一律拒绝；同一剧本内基准版与最新版的场次都允许（合并要用到）。"""
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    script = _script(client, admin, episode["id"])
    version = _version(client, admin, script["id"])
    other_script = _script(client, admin, episode["id"])
    other_version = _version(client, admin, other_script["id"], "另一版")
    foreign_scene = _scene(client, admin, other_version["id"], 1, "别处")

    response = _save(
        client,
        admin,
        version["id"],
        [{"block_type": "动作", "content": "错位段落", "scene_id": foreign_scene["id"]}],
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    latest = _version(client, admin, script["id"], "同剧本新版")
    latest_scene = _scene(client, admin, latest["id"], 1, "旧书店")
    allowed = _save(
        client,
        admin,
        version["id"],
        [{"block_type": "动作", "content": "归场到新版场次", "scene_id": latest_scene["id"]}],
    )
    assert allowed.status_code == 201, allowed.text


def test_member_without_creation_write_can_read_but_not_save(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode = _episode(client, admin, project_id)
    version = _version(client, admin, _script(client, admin, episode["id"])["id"])

    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"reader-{uuid.uuid4().hex[:6]}",
            "name": "只读成员",
            "permissions": ["project.read"],
        },
    ).json()["data"]
    email = f"reader-{uuid.uuid4().hex[:8]}@example.com"
    password = "ReaderPassword1"
    user = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "只读成员",
            "password": password,
            "role_ids": [role["id"]],
        },
    )
    assert user.status_code == 201, user.text
    membership = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=admin["headers"],
        json={"user_id": user.json()["data"]["id"], "project_role": "writer"},
    )
    assert membership.status_code == 201, membership.text
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    readable = client.get(
        f"/api/v1/script-versions/{version['id']}/blocks", headers=headers
    )
    assert readable.status_code == 200, readable.text

    denied = client.post(
        f"/api/v1/script-versions/{version['id']}/blocks",
        headers=headers,
        json={"blocks": [{"block_type": "动作", "content": "无权限写入"}]},
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
