"""B-27 验收：镜头时长、机位、运镜与提示词可写可读。"""

import uuid


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"shot-{uuid.uuid4().hex[:6]}", "title": "Shot Pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_shot_grammar_round_trip(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集"},
    ).json()["data"]
    storyboard = client.post(
        f"/api/v1/episodes/{episode['id']}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1},
    ).json()["data"]

    created = client.post(
        f"/api/v1/storyboards/{storyboard['id']}/shots",
        headers=admin["headers"],
        json={
            "shot_number": 1,
            "shot_size": "close_up",
            "description": "雨夜街口，信封落进水洼",
            "duration_seconds": 6,
            "camera_angle": "平视",
            "camera_move": "缓慢推进",
            "prompt": "雨夜街口，钠灯暖光，信封落水",
        },
    )
    assert created.status_code == 201, created.text
    shot = created.json()["data"]
    assert shot["duration_seconds"] == 6
    assert shot["camera_angle"] == "平视"
    assert shot["camera_move"] == "缓慢推进"
    assert shot["prompt"] == "雨夜街口，钠灯暖光，信封落水"

    listed = client.get(
        f"/api/v1/projects/{project_id}/shots", headers=admin["headers"]
    ).json()
    row = listed["data"][0]
    assert row["duration"] == "6s"
    assert row["angle"] == "平视"
    assert row["move"] == "缓慢推进"
    assert row["frame"] == "近景"


def test_shot_grammar_defaults_stay_empty(client, admin) -> None:
    project = _project(client, admin)
    project_id = project["record_id"]
    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集"},
    ).json()["data"]
    storyboard = client.post(
        f"/api/v1/episodes/{episode['id']}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1},
    ).json()["data"]
    created = client.post(
        f"/api/v1/storyboards/{storyboard['id']}/shots",
        headers=admin["headers"],
        json={"shot_number": 1},
    )
    assert created.status_code == 201, created.text
    shot = created.json()["data"]
    assert shot["duration_seconds"] == 0
    assert shot["camera_angle"] == ""
    assert shot["prompt"] == ""

    listed = client.get(
        f"/api/v1/projects/{project_id}/shots", headers=admin["headers"]
    ).json()["data"][0]
    assert listed["duration"] == "—"
    assert listed["angle"] == "—"
    assert listed["move"] == "—"
