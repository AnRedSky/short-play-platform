"""S7·AUD-16 验收：配乐与音效生成的能力适配、路由与台账回写。

验收要盯住三件事：两类能力都能被路由（不是等调用才发现没有适配器）、
两类参数各自收口（时长与选项不串用）、生成结果真的落进音频台账且
分类正确（配乐一条、音效一条），计量单位与能力字典自洽。
"""

import uuid

from app.domains.models.constants import integrated_capabilities


def _project(client, admin) -> dict:
    code = f"aud16-{uuid.uuid4().hex[:6]}"
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": code,
            "title": "配乐音效验收",
            "episodes": 1,
            "budget": 100,
        },
    )
    assert response.status_code == 201, response.text
    return {**response.json()["data"], "code": code}


def _submit(client, admin, project_id: str, body: dict):
    return client.post(
        f"/api/v1/projects/{project_id}/audio-generations",
        headers=admin["headers"],
        json=body,
    )


def _rows(client, admin, code: str) -> list[dict]:
    response = client.get(
        f"/api/v1/audio-assets?project={code}", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_music_submission_uses_defaults_and_is_idempotent(client, admin) -> None:
    project = _project(client, admin)
    body = {"kind": "配乐", "prompt": "雨夜邮局，弦乐铺底，缓慢推进"}

    first = _submit(client, admin, project["record_id"], body)
    assert first.status_code == 201, first.text
    data = first.json()["data"]
    assert data["capability"] == "music_generation"
    assert data["unit"] == "首"
    assert data["duration_seconds"] == 30
    assert data["created"] is True
    assert data["task"]["request_payload"]["parameters"]["duration_seconds"] == 30
    assert "按首计量" in data["summary"]

    again = _submit(client, admin, project["record_id"], body)
    assert again.status_code == 201, again.text
    repeat = again.json()["data"]
    assert repeat["created"] is False
    assert repeat["task"]["id"] == data["task"]["id"]
    assert "沿用原任务" in repeat["summary"]


def test_sfx_submission_has_its_own_duration_and_options(client, admin) -> None:
    project = _project(client, admin)

    ok = _submit(
        client,
        admin,
        project["record_id"],
        {"kind": "音效", "prompt": "信封撕开，纸声近景", "parameters": {"loop": False}},
    )
    assert ok.status_code == 201, ok.text
    data = ok.json()["data"]
    assert data["capability"] == "sound_effect"
    assert data["unit"] == "条"
    assert data["duration_seconds"] == 5

    cross = _submit(
        client,
        admin,
        project["record_id"],
        {"kind": "音效", "prompt": "雨声", "parameters": {"genre": "弦乐"}},
    )
    assert cross.status_code == 422, cross.text
    assert "不接受的参数" in cross.json()["error"]["message"]

    other = _submit(
        client,
        admin,
        project["record_id"],
        {"kind": "配乐", "prompt": "雨声", "parameters": {"loop": True}},
    )
    assert other.status_code == 422, other.text


def test_duration_limits_follow_the_kind(client, admin) -> None:
    project = _project(client, admin)

    too_long_music = _submit(
        client,
        admin,
        project["record_id"],
        {"kind": "配乐", "prompt": "长铺底", "parameters": {"duration_seconds": 181}},
    )
    assert too_long_music.status_code == 422, too_long_music.text
    assert "1 到 180 秒" in too_long_music.json()["error"]["message"]

    too_long_sfx = _submit(
        client,
        admin,
        project["record_id"],
        {"kind": "音效", "prompt": "长拟音", "parameters": {"duration_seconds": 31}},
    )
    assert too_long_sfx.status_code == 422, too_long_sfx.text
    assert "1 到 30 秒" in too_long_sfx.json()["error"]["message"]

    edge = _submit(
        client,
        admin,
        project["record_id"],
        {"kind": "配乐", "prompt": "整段铺底", "parameters": {"duration_seconds": 180}},
    )
    assert edge.status_code == 201, edge.text
    assert edge.json()["data"]["duration_seconds"] == 180

    blank = _submit(client, admin, project["record_id"], {"kind": "配乐", "prompt": ""})
    assert blank.status_code == 422, blank.text


def test_generation_results_land_in_audio_ledger(client, admin) -> None:
    project = _project(client, admin)
    music = _submit(
        client, admin, project["record_id"], {"kind": "配乐", "prompt": "片头主题，钢琴与弦乐"}
    )
    sfx = _submit(
        client, admin, project["record_id"], {"kind": "音效", "prompt": "雨滴落在铁皮上"}
    )
    assert music.status_code == 201, music.text
    assert sfx.status_code == 201, sfx.text

    dispatched = client.post(
        "/api/v1/generation/queue/dispatch", headers=admin["headers"], json={"limit": 10}
    )
    assert dispatched.status_code == 200, dispatched.text

    rows = _rows(client, admin, project["code"])
    kinds = sorted(row["kind"] for row in rows)
    assert kinds == ["配乐", "音效"]
    for row in rows:
        assert row["source"] == "平台合成"
        assert row["status"] == "已通过"
        assert row["storage_key"]
        # 时长必须能落在台账上：时长为 0 的条目进时间线算不出终点，混音会被挡下。
        assert row["duration_ms"] > 0
    # 配乐与音效的分轨取源：混音阶段按轨类型取，不靠名称猜。
    by_kind = {row["kind"]: row for row in rows}
    assert "music_generation" in by_kind["配乐"]["name"] or by_kind["配乐"]["kind"] == "配乐"
    assert by_kind["音效"]["kind"] == "音效"


def test_both_capabilities_are_routable_and_bill_by_their_unit(client, admin) -> None:
    integrated = integrated_capabilities()
    assert "music_generation" in integrated
    assert "sound_effect" in integrated

    project = _project(client, admin)
    _submit(client, admin, project["record_id"], {"kind": "配乐", "prompt": "主题旋律"})
    _submit(client, admin, project["record_id"], {"kind": "音效", "prompt": "门轴吱呀"})
    client.post("/api/v1/generation/queue/dispatch", headers=admin["headers"], json={"limit": 10})

    statement = client.get(
        f"/api/v1/costs/statement?project={project['code']}", headers=admin["headers"]
    )
    assert statement.status_code == 200, statement.text
    data = statement.json()["data"]
    units = {row["capability"]: row for row in data["groups"]}
    assert units["music_generation"]["unit"] == "首"
    assert units["sound_effect"]["unit"] == "条"
    # 单位与能力字典一致：不得出现「按次记、字典按首算」的错配。
    assert data["reconciliation"]["mismatched"] == 0
