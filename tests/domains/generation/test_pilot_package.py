"""S7·VID-14 验收：小样试跑与批次包。

试跑要能证明三件事：只跑少量镜头、参数按小样档封顶、产出任务与正式任务
可区分且不互相阻塞。批次包要能交出去：按集导出的清单能逐镜对上参数、
状态与失败原因，打成 zip 后三件齐全。
"""

import io
import uuid
import zipfile

from sqlalchemy import select

from app.domains.generation.models import GenerationTask


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"pilot-{uuid.uuid4().hex[:6]}", "title": "试跑验收", "episodes": 1},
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


def _board(client, admin, episode_id: str, *, shots: int, freeze: bool = True) -> dict:
    created = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1, "note": "试跑用分镜"},
    )
    assert created.status_code == 201, created.text
    board = created.json()["data"]
    rows = []
    for index in range(1, shots + 1):
        shot_created = client.post(
            f"/api/v1/storyboards/{board['id']}/shots",
            headers=admin["headers"],
            json={
                "shot_number": index,
                "shot_size": "medium",
                "description": f"第 {index} 镜：雨夜邮局门口",
                "duration_seconds": 5,
                "prompt": "雨夜，冷色调，推镜",
            },
        )
        assert shot_created.status_code == 201, shot_created.text
        shot = shot_created.json()["data"]
        contract = client.post(
            f"/api/v1/shots/{shot['id']}/contracts",
            headers=admin["headers"],
            json={"payload": {"duration_seconds": 5, "camera": "static"}},
        )
        assert contract.status_code == 201, contract.text
        rows.append(shot)
    if freeze:
        locked = client.post(
            f"/api/v1/storyboards/{board['id']}/freeze", headers=admin["headers"]
        )
        assert locked.status_code == 200, locked.text
    return {"id": board["id"], "shots": rows}


def _pilot(client, admin, project_id: str, body: dict | None = None):
    return client.post(
        f"/api/v1/projects/{project_id}/episodes/1/generation-pilot",
        headers=admin["headers"],
        json=body or {"capability": "video_generation"},
    )


def _package(client, admin, project_id: str, query: str = "format=json"):
    return client.get(
        f"/api/v1/projects/{project_id}/episodes/1/generation-batch/package?{query}",
        headers=admin["headers"],
    )


def test_pilot_caps_shots_duration_and_resolution(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _board(client, admin, episode["id"], shots=5)

    response = _pilot(
        client,
        admin,
        project["record_id"],
        {
            "capability": "video_generation",
            "parameters": {"resolution": "1080x1920", "camera": "static"},
            # 默认上限 3 镜：五镜的集也只先跑三镜。
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["mode"] == "pilot"
    assert data["pilot"]["selected"] == 3
    assert data["created"] == 3
    assert data["pilot"]["duration_limit_seconds"] == 4
    assert [item["shot_number"] for item in data["items"]] == [1, 2, 3]
    assert "小样 3 镜" in data["summary"]

    tasks = db_session.scalars(
        select(GenerationTask).where(GenerationTask.project_id == uuid.UUID(project["record_id"]))
    ).all()
    assert len(tasks) == 3
    for task in tasks:
        params = task.request_payload["parameters"]
        # 原镜 5 秒压到 4 秒，原始时长留档，避免回看时分不清是拍短了还是压小了。
        assert params["duration_seconds"] == 4
        assert params["source_duration_seconds"] == 5
        assert params["resolution"] == "540x960"
        assert params["camera"] == "static"
        assert task.request_payload["pilot"] is True
        assert task.idempotency_key.startswith("pilot:1:")


def test_pilot_tasks_do_not_block_formal_batch(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _board(client, admin, episode["id"], shots=2)
    first_shot = board["shots"][0]["id"]

    pilot = _pilot(
        client,
        admin,
        project["record_id"],
        {"capability": "video_generation", "shot_ids": [first_shot]},
    )
    assert pilot.status_code == 201, pilot.text
    assert pilot.json()["data"]["created"] == 1

    # 试跑还在队列里：整集正式提交不被它挡住，两镜都应新提交。
    batch = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/generation-batch",
        headers=admin["headers"],
        json={"capability": "video_generation", "prompt": ""},
    )
    assert batch.status_code == 201, batch.text
    data = batch.json()["data"]
    assert data["requested"] == 2
    assert data["created"] == 2
    assert data["existing"] == 0

    formal = [
        task
        for task in db_session.scalars(
            select(GenerationTask).where(
                GenerationTask.project_id == uuid.UUID(project["record_id"])
            )
        ).all()
        if task.idempotency_key.startswith("batch:")
    ]
    assert len(formal) == 2
    assert all(task.request_payload.get("pilot") is None for task in formal)


def test_pilot_report_verdict_tracks_task_states(client, admin, db_session) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _board(client, admin, episode["id"], shots=2)

    empty = client.get(
        f"/api/v1/projects/{project['record_id']}/episodes/1/generation-pilot",
        headers=admin["headers"],
    )
    assert empty.status_code == 200, empty.text
    assert empty.json()["data"]["verdict"] == "empty"

    pilot = _pilot(
        client,
        admin,
        project["record_id"],
        {"capability": "video_generation", "shot_limit": 2},
    )
    assert pilot.status_code == 201, pilot.text

    pending = client.get(
        f"/api/v1/projects/{project['record_id']}/episodes/1/generation-pilot",
        headers=admin["headers"],
    ).json()["data"]
    assert pending["verdict"] == "pending"
    assert pending["totals"]["inflight"] == 2

    tasks = db_session.scalars(
        select(GenerationTask).where(GenerationTask.project_id == uuid.UUID(project["record_id"]))
    ).all()
    for task in tasks:
        task.status = "succeeded"
    db_session.commit()

    ready = client.get(
        f"/api/v1/projects/{project['record_id']}/episodes/1/generation-pilot",
        headers=admin["headers"],
    ).json()["data"]
    assert ready["verdict"] == "ready"
    assert "全部成功" in ready["text"]
    assert ready["totals"]["succeeded"] == 2

    tasks[0].status = "failed"
    tasks[0].error_code = "PROVIDER_UNAVAILABLE"
    tasks[0].error_message = "供应商不可达"
    db_session.commit()

    blocked = client.get(
        f"/api/v1/projects/{project['record_id']}/episodes/1/generation-pilot",
        headers=admin["headers"],
    ).json()["data"]
    assert blocked["verdict"] == "blocked"
    assert blocked["totals"]["failed"] == 1
    failures = [item for item in blocked["items"] if item["error_code"]]
    assert failures[0]["error_message"] == "供应商不可达"


def test_package_json_lists_shots_with_totals(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _board(client, admin, episode["id"], shots=2)
    client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/generation-batch",
        headers=admin["headers"],
        json={"capability": "video_generation", "prompt": ""},
    )

    response = _package(client, admin, project["record_id"])
    assert response.status_code == 200, response.text
    package = response.json()["data"]
    assert package["package_version"] == "1"
    assert package["episode_number"] == 1
    assert package["storyboard"]["version"] == "v1"
    assert package["totals"]["shots"] == 2
    assert package["totals"]["with_task"] == 2
    assert [row["shot_number"] for row in package["shots"]] == [1, 2]
    assert package["shots"][0]["task_status"] in ("queued", "pending")
    assert {item["name"] for item in package["files"]} == {
        "批次清单.json",
        "逐镜清单.csv",
        "说明.txt",
    }
    assert "不含小样试跑" in package["hint"]


def test_package_zip_contains_manifest_csv_and_readme(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _board(client, admin, episode["id"], shots=2)
    client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/1/generation-batch",
        headers=admin["headers"],
        json={"capability": "video_generation", "prompt": ""},
    )

    response = _package(client, admin, project["record_id"], "format=zip")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert "episode-1-batch-package.zip" in response.headers["content-disposition"]

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert names == {"批次清单.json", "逐镜清单.csv", "说明.txt"}
        table = archive.read("逐镜清单.csv").decode("utf-8-sig")
        lines = [line for line in table.splitlines() if line.strip()]
        assert lines[0].startswith("镜号,时长（秒）,镜别,提示词")
        assert len(lines) == 4  # 表头 + 两镜 + 合计
        assert lines[-1].startswith("合计,10,")
        readme = archive.read("说明.txt").decode("utf-8")
        assert "包版本：1" in readme
        assert "本包共 2 镜" in readme


def test_package_can_include_pilot_rows(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    board = _board(client, admin, episode["id"], shots=2)
    _pilot(
        client,
        admin,
        project["record_id"],
        {"capability": "video_generation", "shot_ids": [board["shots"][0]["id"]]},
    )

    formal_only = _package(client, admin, project["record_id"]).json()["data"]
    assert formal_only["totals"]["with_task"] == 0
    assert formal_only["totals"]["pilot_rows"] == 0

    with_pilot = _package(
        client, admin, project["record_id"], "format=json&include_pilot=true"
    ).json()["data"]
    assert with_pilot["totals"]["with_task"] == 1
    assert with_pilot["totals"]["pilot_rows"] == 1
    assert with_pilot["shots"][0]["pilot"] is True
    assert "含小样试跑" in with_pilot["hint"]


def test_pilot_rejects_other_capability_and_missing_plan(client, admin) -> None:
    project = _project(client, admin)
    episode = _episode(client, admin, project["record_id"])
    _board(client, admin, episode["id"], shots=2)

    other = _pilot(client, admin, project["record_id"], {"capability": "tts"})
    assert other.status_code == 422, other.text
    assert "只针对视频镜头" in other.json()["error"]["message"]

    no_plan = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes",
        headers=admin["headers"],
        json={"episode_number": 2, "title": "第二集", "synopsis": ""},
    )
    assert no_plan.status_code == 201, no_plan.text
    missing = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes/2/generation-pilot",
        headers=admin["headers"],
        json={"capability": "video_generation"},
    )
    assert missing.status_code == 404, missing.text
    assert "分镜" in missing.json()["error"]["message"]
