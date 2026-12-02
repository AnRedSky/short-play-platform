"""S7·PRJ-08：项目画像字段可检索、可统计。"""

import uuid


def _create(client, admin, *, code, genre="", audience="", style="", duration=""):
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": code,
            "title": f"Project {code}",
            "summary": "画像字段",
            "genre": genre,
            "audience": audience,
            "style": style,
            "duration": duration,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _codes(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {row["id"] for row in response.json()["data"]}


def test_projects_are_searchable_by_genre_and_audience(client, admin):
    tag = uuid.uuid4().hex[:6]
    suspense = f"悬疑-{tag}"
    romance = f"言情-{tag}"
    first = _create(client, admin, code=f"pf-{tag}-1", genre=suspense, audience="青年女性")
    second = _create(client, admin, code=f"pf-{tag}-2", genre=romance, audience="男性向")
    _create(client, admin, code=f"pf-{tag}-3", genre=suspense, audience="男性向")

    by_genre = _codes(
        client.get(f"/api/v1/projects?genre={suspense}", headers=admin["headers"])
    )
    assert by_genre == {first["id"], f"pf-{tag}-3"}

    by_audience = _codes(
        client.get("/api/v1/projects?audience=男性向", headers=admin["headers"])
    )
    assert by_audience == {second["id"], f"pf-{tag}-3"}

    combined = _codes(
        client.get(
            f"/api/v1/projects?genre={suspense}&audience=男性向", headers=admin["headers"]
        )
    )
    assert combined == {f"pf-{tag}-3"}

    multi = _codes(
        client.get(
            f"/api/v1/projects?genre={suspense},{romance}", headers=admin["headers"]
        )
    )
    assert multi == {first["id"], second["id"], f"pf-{tag}-3"}

    assert _codes(client.get("/api/v1/projects?genre=", headers=admin["headers"])) >= {
        first["id"],
        second["id"],
    }


def test_profile_stats_group_projects_and_keep_unlabeled_visible(client, admin):
    tag = uuid.uuid4().hex[:6]
    genre = f"科幻-{tag}"
    _create(client, admin, code=f"ps-{tag}-1", genre=genre, audience="全龄")
    _create(client, admin, code=f"ps-{tag}-2", genre=genre, audience="全龄")
    _create(client, admin, code=f"ps-{tag}-3", genre="", audience="")

    response = client.get(
        "/api/v1/projects/profile-stats?dimension=genre,audience", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    dims = {row["key"]: row for row in response.json()["data"]["dimensions"]}
    assert set(dims) == {"genre", "audience"}
    assert dims["genre"]["label"] == "题材"

    genre_items = {item["value"]: item["projects"] for item in dims["genre"]["items"]}
    assert genre_items[genre] == 2
    assert genre_items["未标注"] >= 1
    assert dims["genre"]["total"] == sum(item["projects"] for item in dims["genre"]["items"])
    # 排序按项目数降序，占比最高的题材排在最前。
    assert dims["genre"]["items"][0]["value"] == genre

    full = client.get("/api/v1/projects/profile-stats", headers=admin["headers"])
    assert full.status_code == 200, full.text
    assert {row["key"] for row in full.json()["data"]["dimensions"]} == {
        "genre",
        "audience",
        "style",
        "duration",
    }

    unknown = client.get(
        "/api/v1/projects/profile-stats?dimension=unknown", headers=admin["headers"]
    )
    assert unknown.status_code == 200
    assert unknown.json()["data"]["dimensions"] == []


def test_profile_filters_respect_project_visibility(client, admin):
    tag = uuid.uuid4().hex[:6]
    genre = f"纪录-{tag}"
    created = _create(client, admin, code=f"pv-{tag}", genre=genre)

    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={"code": f"viewer-{tag}", "name": "查看者", "permissions": ["project.read"]},
    ).json()["data"]
    email = f"viewer-{tag}@example.com"
    password = "MemberPassword1"
    member_payload = {
        "email": email,
        "full_name": "查看者",
        "password": password,
        "role_ids": [role["id"]],
    }
    user = client.post(
        "/api/v1/users", headers=admin["headers"], json=member_payload
    ).json()["data"]
    tokens = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).json()["data"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # 非项目成员：筛选同样受可见范围约束，看不到别人项目。
    hidden = _codes(client.get(f"/api/v1/projects?genre={genre}", headers=headers))
    assert created["id"] not in hidden

    added = client.post(
        f"/api/v1/projects/{created['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": user["id"], "project_role": "writer"},
    )
    assert added.status_code == 201, added.text

    visible = _codes(client.get(f"/api/v1/projects?genre={genre}", headers=headers))
    assert created["id"] in visible

    stats = client.get("/api/v1/projects/profile-stats?dimension=genre", headers=headers)
    assert stats.status_code == 200, stats.text
    values = {
        item["value"] for item in stats.json()["data"]["dimensions"][0]["items"]
    }
    assert genre in values
