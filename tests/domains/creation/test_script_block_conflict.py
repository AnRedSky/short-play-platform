"""S3·SCR-16：正文段落级并发控制。

两人从同一版各改一段时，后提交者不应覆盖先提交者的段落，而应合并出「两处改动都在」的
新版本；只有同一段被两人同时改过、或该段已被他人删掉，才报冲突并把冲突段落列清楚。
"""

import uuid

from sqlalchemy import update

from app.domains.creation.models import ScriptBlock


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"cf-{uuid.uuid4().hex[:6]}", "title": "并发控制验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _draft(client, admin, blocks: list[dict]) -> dict:
    """建一份已有三段的正文，返回其版本号与段落（作为两人共同的起点）。"""
    project = _project(client, admin)
    episode = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes",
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
        json={"content": ""},
    ).json()["data"]
    saved = client.post(
        f"/api/v1/script-versions/{version['id']}/blocks",
        headers=admin["headers"],
        json={"blocks": blocks},
    )
    assert saved.status_code == 201, saved.text
    return saved.json()["data"]


def _blocks_from(payload: dict) -> list[dict]:
    return [
        {
            "block_type": row["block_type"],
            "speaker": row["speaker"],
            "content": row["content"],
            "base_block_number": row["block_number"],
            "base_revision": row["revision"],
        }
        for row in payload["blocks"]
    ]


def _save(client, admin, version_id: str, blocks: list[dict]):
    return client.post(
        f"/api/v1/script-versions/{version_id}/blocks",
        headers=admin["headers"],
        json={"blocks": blocks},
    )


START = [
    {"block_type": "动作", "content": "雨夜，林夏冲进旧书店。"},
    {"block_type": "对白", "speaker": "林夏", "content": "还有别的版本吗？"},
    {"block_type": "对白", "speaker": "店主", "content": "最后一本。"},
]


def test_two_editors_changing_different_blocks_both_keep_their_edit(client, admin) -> None:
    base = _draft(client, admin, START)

    first = _blocks_from(base)
    first[0]["content"] = "雨夜，林夏冲进旧书店，浑身是水。"
    saved_first = _save(client, admin, base["version"]["id"], first)
    assert saved_first.status_code == 201, saved_first.text

    second = _blocks_from(base)
    second[2]["content"] = "最后一本，三年前就该卖了。"
    saved_second = _save(client, admin, base["version"]["id"], second)
    assert saved_second.status_code == 201, saved_second.text

    merged = saved_second.json()["data"]
    assert merged["merge"]["merged"] is True
    assert merged["merge"]["latestVersion"] == 3
    contents = [row["content"] for row in merged["blocks"]]
    assert contents == [
        "雨夜，林夏冲进旧书店，浑身是水。",
        "还有别的版本吗？",
        "最后一本，三年前就该卖了。",
    ]


def test_same_block_edited_twice_is_reported_as_conflict(client, admin) -> None:
    base = _draft(client, admin, START)

    first = _blocks_from(base)
    first[1]["content"] = "还有别的版本吗？（甲改）"
    assert _save(client, admin, base["version"]["id"], first).status_code == 201

    second = _blocks_from(base)
    second[1]["content"] = "还有别的版本吗？（乙改）"
    response = _save(client, admin, base["version"]["id"], second)

    assert response.status_code == 409, response.text
    error = response.json()["error"]
    assert error["code"] == "SCRIPT_BLOCK_CONFLICT"
    assert error["details"]["latest_version"] == 3
    assert error["details"]["blocks"] == [{"block_number": 2, "reason": "该段已被他人修改"}]

    latest = client.get(
        f"/api/v1/scripts/{base['version']['script_id']}/versions",
        headers=admin["headers"],
    ).json()["data"]
    assert [row["version_number"] for row in latest] == [1, 2, 3]


def test_untouched_block_submission_keeps_the_other_side_edit(client, admin) -> None:
    base = _draft(client, admin, START)

    first = _blocks_from(base)
    first[0]["content"] = "雨夜，林夏冲进旧书店，浑身是水。"
    assert _save(client, admin, base["version"]["id"], first).status_code == 201

    # 乙只是重新保存一遍，没改任何段：不应报冲突，也不能把甲改好的段落冲掉。
    response = _save(client, admin, base["version"]["id"], _blocks_from(base))

    assert response.status_code == 201, response.text
    contents = [row["content"] for row in response.json()["data"]["blocks"]]
    assert contents[0] == "雨夜，林夏冲进旧书店，浑身是水。"
    assert response.json()["data"]["merge"]["merged"] is True


def test_stale_block_revision_is_rejected(client, admin, db_session) -> None:
    base = _draft(client, admin, START)
    db_session.execute(
        update(ScriptBlock)
        .where(
            ScriptBlock.script_version_id == uuid.UUID(base["version"]["id"]),
            ScriptBlock.block_number == 1,
        )
        .values(revision=5)
    )
    db_session.commit()

    stale = _blocks_from(base)
    stale[0]["content"] = "按旧修订号提交的改动"
    response = _save(client, admin, base["version"]["id"], stale)

    assert response.status_code == 409, response.text
    reasons = [row["reason"] for row in response.json()["error"]["details"]["blocks"]]
    assert reasons == ["该段版本落后，请刷新后重试"]


def test_new_block_is_appended_after_merge(client, admin) -> None:
    base = _draft(client, admin, START)

    first = _blocks_from(base)
    first[0]["content"] = "雨夜，林夏冲进旧书店，浑身是水。"
    assert _save(client, admin, base["version"]["id"], first).status_code == 201

    second = _blocks_from(base)
    second.append({"block_type": "转场", "content": "切至街口"})
    response = _save(client, admin, base["version"]["id"], second)

    assert response.status_code == 201, response.text
    blocks = response.json()["data"]["blocks"]
    assert [row["block_type"] for row in blocks] == ["动作", "对白", "对白", "转场"]
    assert blocks[0]["content"] == "雨夜，林夏冲进旧书店，浑身是水。"
    assert blocks[-1]["content"] == "切至街口"


def test_saving_from_a_foreign_script_base_is_rejected(client, admin) -> None:
    base = _draft(client, admin, START)
    other = _draft(client, admin, START)

    response = client.post(
        f"/api/v1/script-versions/{base['version']['id']}/blocks",
        headers=admin["headers"],
        json={
            "blocks": [{"block_type": "动作", "content": "跨剧本提交"}],
            "base_version_id": other["version"]["id"],
        },
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
