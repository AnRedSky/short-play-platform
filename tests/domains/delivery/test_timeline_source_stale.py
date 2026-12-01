"""时间线上游过期传播：剧本换版或分镜变更后，旧草稿不能直接冻结。

时间线只是拍摄成果的编排，上游剧本与分镜一变，按旧稿排出来的片子就不再对应；
这里验证读取时能看见过期、冻结被拦下、重建一次即可恢复。
"""

import uuid

from app.domains.delivery import repository as delivery_repo


def _project(client, admin, db_session) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"src-{uuid.uuid4().hex[:6]}", "name": "上游指纹验收"},
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    from app.domains.projects.models import Project

    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "后期制作中"
    db_session.commit()
    return project


def _draft(client, admin, project: dict) -> dict:
    created = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": 1,
            "tracks": [
                {
                    "kind": "video",
                    "name": "视频轨",
                    "items": [{"id": "V1", "label": "镜头1", "shot": 1, "start": 0, "end": 1000}],
                }
            ],
            "timebase": 25,
            "duration_ms": 1000,
            "note": "上游指纹验收",
        },
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]


def _new_script_version(client, admin, project: dict) -> None:
    """给该集剧本追加一版：真实业务里改稿就是新增版本。"""
    episodes = client.get(
        f"/api/v1/projects/{project['record_id']}/episodes", headers=admin["headers"]
    )
    assert episodes.status_code == 200, episodes.text
    rows = episodes.json()["data"]
    if not rows:
        created = client.post(
            f"/api/v1/projects/{project['record_id']}/episodes",
            headers=admin["headers"],
            json={"episode_number": 1, "title": "第一集", "synopsis": "雨夜开场"},
        )
        assert created.status_code == 201, created.text
        rows = [created.json()["data"]]
    episode = rows[0]

    script = client.post(
        f"/api/v1/episodes/{episode['id']}/scripts",
        headers=admin["headers"],
        json={"title": "第一集剧本"},
    )
    assert script.status_code == 201, script.text
    script_ref = script.json()["data"]
    version = client.post(
        f"/api/v1/scripts/{script_ref['id']}/versions",
        headers=admin["headers"],
        json={"content": "改写后的第一集：开场改成雨夜。"},
    )
    assert version.status_code == 201, version.text


def test_script_change_makes_draft_stale(client, admin, db_session):
    project = _project(client, admin, db_session)
    draft = _draft(client, admin, project)
    assert draft["sourceStale"] is False

    _new_script_version(client, admin, project)

    rows = client.get(
        f"/api/v1/projects/{project['record_id']}/timelines", headers=admin["headers"]
    )
    assert rows.status_code == 200, rows.text
    current = next(row for row in rows.json()["data"] if row["record_id"] == draft["record_id"])
    assert current["sourceStale"] is True
    assert current["source"]["script"] is None
    assert current["sourceNow"]["script"]["version"] == 1

    frozen = client.post(f"/api/v1/timelines/{draft['version']}/freeze", headers=admin["headers"])
    assert frozen.status_code == 409, frozen.text
    assert frozen.json()["error"]["code"] == "TIMELINE_SOURCE_STALE"


def test_rebuild_syncs_the_upstream_digest(client, admin, db_session):
    project = _project(client, admin, db_session)
    draft = _draft(client, admin, project)
    _new_script_version(client, admin, project)

    rebuilt = client.post(
        f"/api/v1/timelines/{draft['version']}/rebuild", headers=admin["headers"]
    )
    assert rebuilt.status_code == 200, rebuilt.text
    assert rebuilt.json()["data"]["sourceStale"] is False

    timeline = delivery_repo.get_timeline(db_session, uuid.UUID(draft["record_id"]))
    assert timeline is not None
    assert timeline.source_snapshot["script"]["version"] == 1

    frozen = client.post(f"/api/v1/timelines/{draft['version']}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text
