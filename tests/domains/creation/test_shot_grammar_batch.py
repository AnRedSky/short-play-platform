"""B-27 收尾：镜头语法字段的批量维护口径。"""

import uuid


def _storyboard(client, admin, *, shot_numbers: tuple[int, ...] = (1, 2)) -> dict:
    project = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"grammar-{uuid.uuid4().hex[:6]}", "title": "Grammar Batch"},
    ).json()["data"]
    episode = client.post(
        f"/api/v1/projects/{project['record_id']}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第一集"},
    ).json()["data"]
    storyboard = client.post(
        f"/api/v1/episodes/{episode['id']}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1},
    ).json()["data"]
    shots = []
    for number in shot_numbers:
        created = client.post(
            f"/api/v1/storyboards/{storyboard['id']}/shots",
            headers=admin["headers"],
            json={"shot_number": number, "description": f"镜头 {number}"},
        )
        assert created.status_code == 201, created.text
        shots.append(created.json()["data"])
    return {"project_id": project["record_id"], "storyboard_id": storyboard["id"], "shots": shots}


def test_batch_patch_updates_only_given_fields(client, admin) -> None:
    setup = _storyboard(client, admin)
    first, second = setup["shots"]

    response = client.patch(
        f"/api/v1/storyboards/{setup['storyboard_id']}/shots/grammar",
        headers=admin["headers"],
        json={
            "shots": [
                {
                    "shot_id": first["id"],
                    "duration_seconds": 8,
                    "camera_angle": "俯拍",
                    "camera_move": "横移",
                },
                {"shot_id": second["id"], "shot_size": "close_up"},
            ]
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["updated"] == 2
    assert data["changed"] == 2
    by_id = {row["id"]: row for row in data["shots"]}
    assert by_id[first["id"]]["duration_seconds"] == 8
    assert by_id[first["id"]]["camera_angle"] == "俯拍"
    assert by_id[first["id"]]["camera_move"] == "横移"
    assert by_id[first["id"]]["shot_size"] == "medium"
    assert by_id[second["id"]]["shot_size"] == "close_up"
    assert by_id[second["id"]]["description"] == "镜头 2"

    listed = client.get(
        f"/api/v1/projects/{setup['project_id']}/shots", headers=admin["headers"]
    ).json()["data"]
    assert listed[0]["duration"] == "8s"
    assert listed[0]["angle"] == "俯拍"


def test_batch_patch_is_idempotent_for_unchanged_values(client, admin) -> None:
    setup = _storyboard(client, admin)
    first = setup["shots"][0]
    body = {"shots": [{"shot_id": first["id"], "duration_seconds": 5}]}

    first_call = client.patch(
        f"/api/v1/storyboards/{setup['storyboard_id']}/shots/grammar",
        headers=admin["headers"],
        json=body,
    )
    second_call = client.patch(
        f"/api/v1/storyboards/{setup['storyboard_id']}/shots/grammar",
        headers=admin["headers"],
        json=body,
    )
    assert first_call.json()["data"]["changed"] == 1
    assert second_call.json()["data"] == {
        "shots": second_call.json()["data"]["shots"],
        "updated": 1,
        "changed": 0,
    }


def test_batch_patch_rejects_a_shot_from_another_plan(client, admin) -> None:
    first_plan = _storyboard(client, admin, shot_numbers=(1,))
    other_plan = _storyboard(client, admin, shot_numbers=(1,))

    response = client.patch(
        f"/api/v1/storyboards/{first_plan['storyboard_id']}/shots/grammar",
        headers=admin["headers"],
        json={"shots": [{"shot_id": other_plan["shots"][0]["id"], "duration_seconds": 4}]},
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "shot_not_in_storyboard"


def test_batch_patch_rejects_a_frozen_plan(client, admin) -> None:
    setup = _storyboard(client, admin, shot_numbers=(1,))
    shot_id = setup["shots"][0]["id"]
    contract = client.post(
        f"/api/v1/shots/{shot_id}/contracts",
        headers=admin["headers"],
        json={"payload": {"prompt": "雨夜街口"}},
    )
    assert contract.status_code == 201, contract.text
    frozen = client.post(
        f"/api/v1/storyboards/{setup['storyboard_id']}/freeze",
        headers=admin["headers"],
        json={},
    )
    assert frozen.status_code == 200, frozen.text

    response = client.patch(
        f"/api/v1/storyboards/{setup['storyboard_id']}/shots/grammar",
        headers=admin["headers"],
        json={"shots": [{"shot_id": shot_id, "camera_move": "推近"}]},
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "plan_already_frozen"
