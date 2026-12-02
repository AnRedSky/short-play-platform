"""S5·SBD-09 / SBD-12 验收：计划齐备度汇总、固化前提示与集内时长容差。"""

import uuid


def _project(client, admin, db_session, duration: str = "90 秒") -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"rdy-{uuid.uuid4().hex[:6]}",
            "name": "齐备度试点",
            "episodes": 1,
            "ratio": "9:16",
            "duration": duration,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _episode(client, admin, project_id: str) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第 1 集"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _storyboard(client, admin, episode_id: str) -> str:
    response = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _shot(client, admin, storyboard_id: str, number: int, **fields) -> str:
    payload = {"shot_number": number, "shot_size": "wide", "description": "雨夜街口"}
    payload.update(fields)
    response = client.post(
        f"/api/v1/storyboards/{storyboard_id}/shots",
        headers=admin["headers"],
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _contract(client, admin, shot_id: str) -> None:
    response = client.post(
        f"/api/v1/shots/{shot_id}/contracts",
        headers=admin["headers"],
        json={"payload": {"duration_seconds": 5, "camera": "static"}},
    )
    assert response.status_code == 201, response.text


def _prepared(client, admin, db_session, **shot_fields) -> dict:
    project = _project(client, admin, db_session)
    episode_id = _episode(client, admin, project["record_id"])
    storyboard_id = _storyboard(client, admin, episode_id)
    shots = [_shot(client, admin, storyboard_id, 1, **shot_fields)]
    return {"project": project, "storyboard": storyboard_id, "shots": shots}


def _readiness(client, admin, storyboard_id: str):
    return client.get(
        f"/api/v1/storyboards/{storyboard_id}/readiness", headers=admin["headers"]
    )


def test_readiness_lists_missing_items_per_shot(client, admin, db_session) -> None:
    data = _prepared(client, admin, db_session)
    report = _readiness(client, admin, data["storyboard"])
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["meta"] == {"ready": False, "blockers": 1}
    item = body["data"]["items"][0]
    assert item["shot"] == 1
    assert item["missing"] == ["缺少镜头契约", "时长未填"]
    assert body["data"]["contracted"] == 0
    assert body["data"]["ready_ratio"] == "0%"

    _contract(client, admin, data["shots"][0])
    after = _readiness(client, admin, data["storyboard"]).json()["data"]
    assert after["contracted"] == 1
    assert after["items"][0]["missing"] == ["时长未填"]
    # 时长未填只提示不阻断：先排镜头后补时长是正常流程。
    assert after["ready"] is True
    assert after["ready_ratio"] == "100%"


def test_episode_duration_overflow_blocks_freezing(client, admin, db_session) -> None:
    project = _project(client, admin, db_session)
    episode_id = _episode(client, admin, project["record_id"])
    storyboard_id = _storyboard(client, admin, episode_id)
    # 四镜各 25 秒合计 100 秒：单镜都在区间内，超的是集内合计上限（90 + 9 秒）。
    shots = [
        _shot(client, admin, storyboard_id, number, duration_seconds=25)
        for number in range(1, 5)
    ]
    for shot_id in shots:
        _contract(client, admin, shot_id)

    report = _readiness(client, admin, storyboard_id).json()["data"]
    assert report["duration"]["total"] == 100
    assert report["duration"]["target"] == 90
    assert report["duration"]["tolerance"] == 9
    assert report["duration"]["delta"] == 10
    assert report["duration"]["overflow"] == 1
    assert report["duration"]["ok"] is False
    assert report["blockers"][0]["kind"] == "集内时长"
    assert "偏差 +10 秒" in report["blockers"][0]["text"]

    blocked = client.post(
        f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
    )
    assert blocked.status_code == 422, blocked.text
    error = blocked.json()["error"]
    assert error["code"] == "storyboard_readiness_failed"
    assert error["details"]["duration"]["delta"] == 10
    assert "偏差 +10 秒" in error["details"]["blockers"][0]["text"]


def test_episode_duration_underfill_is_reported_without_blocking(
    client, admin, db_session
) -> None:
    """排得比目标短只是还没排满：明细里给偏差，但不拦固化。"""
    data = _prepared(client, admin, db_session, duration_seconds=20)
    _contract(client, admin, data["shots"][0])
    report = _readiness(client, admin, data["storyboard"]).json()["data"]
    assert report["duration"]["delta"] == -70
    assert report["duration"]["underfilled"] is True
    assert report["duration"]["ok"] is True
    assert report["ready"] is True

    frozen = client.post(
        f"/api/v1/storyboards/{data['storyboard']}/freeze", headers=admin["headers"]
    )
    assert frozen.status_code == 200, frozen.text


def test_shot_duration_outside_the_range_is_reported(client, admin, db_session) -> None:
    data = _prepared(client, admin, db_session, duration_seconds=45)
    _contract(client, admin, data["shots"][0])
    report = _readiness(client, admin, data["storyboard"]).json()["data"]
    assert report["items"][0]["missing"] == ["时长超出单镜区间 1–30 秒"]
    assert report["blockers"][0]["text"] == "时长超出单镜区间 1–30 秒"


def test_export_writes_one_row_per_shot(client, admin, db_session) -> None:
    data = _prepared(client, admin, db_session)
    response = client.get(
        f"/api/v1/storyboards/{data['storyboard']}/readiness/export", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    text = response.content.decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0] == "集号,计划版本,镜头号,齐备,缺失项,时长（秒）"
    assert len(lines) == 2
    assert "缺少镜头契约" in text
    assert "attachment" in response.headers["content-disposition"]
