import uuid

from fastapi.testclient import TestClient


def _headers(admin: dict) -> dict:
    return admin["headers"]


def _create_project(client: TestClient, admin: dict) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=_headers(admin),
        json={"code": f"p-{uuid.uuid4().hex[:6]}", "title": "Pilot Drama"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_creation_flow_from_episode_to_shot_contract(client, admin):
    project = _create_project(client, admin)
    project_id = project["record_id"]

    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=_headers(admin),
        json={"episode_number": 1, "title": "Pilot", "synopsis": "A hook in ten seconds."},
    )
    assert episode.status_code == 201, episode.text
    episode_id = episode.json()["data"]["id"]

    # Episode numbering is unique per project.
    duplicate_episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=_headers(admin),
        json={"episode_number": 1, "title": "Duplicate"},
    )
    assert duplicate_episode.status_code == 409

    story = client.post(
        f"/api/v1/projects/{project_id}/stories",
        headers=_headers(admin),
        json={"title": "Season One", "logline": "Revenge in a small town."},
    )
    assert story.status_code == 201, story.text

    bible_v1 = client.post(
        f"/api/v1/projects/{project_id}/story-bibles",
        headers=_headers(admin),
        json={"content": {"world": "coastal town", "tone": "noir"}},
    )
    assert bible_v1.status_code == 201
    assert bible_v1.json()["data"]["version_number"] == 1

    bible_v2 = client.post(
        f"/api/v1/projects/{project_id}/story-bibles",
        headers=_headers(admin),
        json={"content": {"world": "coastal town", "tone": "noir", "arc": "betrayal"}},
    )
    assert bible_v2.status_code == 201
    assert bible_v2.json()["data"]["version_number"] == 2

    script = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        headers=_headers(admin),
        json={"title": "Ep1 Draft"},
    )
    assert script.status_code == 201, script.text
    script_id = script.json()["data"]["id"]

    version_one = client.post(
        f"/api/v1/scripts/{script_id}/versions",
        headers=_headers(admin),
        json={"content": "INT. HARBOR - NIGHT"},
    )
    assert version_one.status_code == 201
    assert version_one.json()["data"]["version_number"] == 1

    version_two = client.post(
        f"/api/v1/scripts/{script_id}/versions",
        headers=_headers(admin),
        json={"content": "INT. HARBOR - NIGHT (revised)"},
    )
    assert version_two.status_code == 201
    assert version_two.json()["data"]["version_number"] == 2

    versions = client.get(f"/api/v1/scripts/{script_id}/versions", headers=_headers(admin))
    assert [row["version_number"] for row in versions.json()["data"]] == [1, 2]

    version_id = version_two.json()["data"]["id"]
    scene = client.post(
        f"/api/v1/script-versions/{version_id}/scenes",
        headers=_headers(admin),
        json={"scene_number": 1, "location": "Harbor", "time_of_day": "NIGHT"},
    )
    assert scene.status_code == 201
    scene_id = scene.json()["data"]["id"]

    duplicate_scene = client.post(
        f"/api/v1/script-versions/{version_id}/scenes",
        headers=_headers(admin),
        json={"scene_number": 1, "location": "Pier"},
    )
    assert duplicate_scene.status_code == 409

    dialogue = client.post(
        f"/api/v1/script-scenes/{scene_id}/dialogues",
        headers=_headers(admin),
        json={"order_number": 1, "character_name": "Lin", "content": "You came back."},
    )
    assert dialogue.status_code == 201, dialogue.text

    duplicate_dialogue = client.post(
        f"/api/v1/script-scenes/{scene_id}/dialogues",
        headers=_headers(admin),
        json={"order_number": 1, "character_name": "Wei", "content": "I never left."},
    )
    assert duplicate_dialogue.status_code == 409

    character = client.post(
        f"/api/v1/projects/{project_id}/characters",
        headers=_headers(admin),
        json={"name": "Lin", "description": "Harbor detective"},
    )
    assert character.status_code == 201
    character_id = character.json()["data"]["id"]

    character_version = client.post(
        f"/api/v1/characters/{character_id}/versions",
        headers=_headers(admin),
        json={"appearance": "short hair, raincoat", "prompt": "noir detective"},
    )
    assert character_version.status_code == 201
    assert character_version.json()["data"]["version_number"] == 1

    second_character_version = client.post(
        f"/api/v1/characters/{character_id}/versions",
        headers=_headers(admin),
        json={"appearance": "short hair, black coat", "prompt": "noir detective v2"},
    )
    assert second_character_version.status_code == 201
    assert second_character_version.json()["data"]["version_number"] == 2

    detail = client.get(f"/api/v1/characters/{character_id}", headers=_headers(admin))
    assert [row["version_number"] for row in detail.json()["data"]["versions"]] == [1, 2]

    production_scene = client.post(
        f"/api/v1/projects/{project_id}/scenes",
        headers=_headers(admin),
        json={
            "name": "Harbor Docks",
            "description": "Wet concrete at night",
            "scene_type": "外景",
            "layout": "卸货平台与吊机，左侧仓库门半开",
            "lighting": "码头钠灯压低，水面反光",
            "color_tone": "冷蓝压暗",
            "props_note": "沾水的木箱与一卷缆绳",
        },
    )
    assert production_scene.status_code == 201
    production_scene_id = production_scene.json()["data"]["id"]

    # 场景档案建档即写全：定稿页的场景需求靠这几项，建完不能还是空卡片。
    scene_rows = client.get(f"/api/v1/projects/{project_id}/summary", headers=_headers(admin))
    assert scene_rows.status_code == 200, scene_rows.text
    located = [
        row
        for row in scene_rows.json()["data"]["locations"]
        if row["name"] == "Harbor Docks"
    ][0]
    assert located["type"] == "外景"
    assert located["layout"] == "卸货平台与吊机，左侧仓库门半开"
    assert located["light"] == "码头钠灯压低，水面反光"
    assert located["color"] == "冷蓝压暗"
    assert located["props"] == "沾水的木箱与一卷缆绳"

    # 档案建完还要能改：补录时漏掉的陈设、光线与色调都应就地补上。
    scene_patch = client.patch(
        f"/api/v1/scenes/{production_scene_id}",
        headers=_headers(admin),
        json={
            "name": "Harbor Docks",
            "description": "Wet concrete at night",
            "scene_type": "外景",
            "layout": "卸货平台、吊机与半开的仓库门",
            "lighting": "码头钠灯压低压暗",
            "color_tone": "冷蓝偏青",
            "props_note": "沾水的木箱、一卷缆绳与一只铁皮桶",
        },
    )
    assert scene_patch.status_code == 200, scene_patch.text
    scene_rows = client.get(f"/api/v1/projects/{project_id}/summary", headers=_headers(admin))
    located = [
        row
        for row in scene_rows.json()["data"]["locations"]
        if row["name"] == "Harbor Docks"
    ][0]
    assert located["layout"] == "卸货平台、吊机与半开的仓库门"
    assert located["light"] == "码头钠灯压低压暗"
    assert located["color"] == "冷蓝偏青"
    assert located["props"] == "沾水的木箱、一卷缆绳与一只铁皮桶"

    # 改名撞上同项目已有场景要拦住，不能悄悄建出两张同名档案。
    client.post(
        f"/api/v1/projects/{project_id}/scenes",
        headers=_headers(admin),
        json={"name": "Pier Office"},
    )
    rename_conflict = client.patch(
        f"/api/v1/scenes/{production_scene_id}",
        headers=_headers(admin),
        json={"name": "Pier Office"},
    )
    assert rename_conflict.status_code == 409

    prop = client.post(
        f"/api/v1/projects/{project_id}/props",
        headers=_headers(admin),
        json={
            "name": "Case File",
            "description": "Water damaged",
            "kind": "服装",
            "owner": "Lin",
            "state": "第一集封面完好",
        },
    )
    assert prop.status_code == 201
    prop_id = prop.json()["data"]["id"]

    prop_version = client.post(
        f"/api/v1/props/{prop_id}/versions",
        headers=_headers(admin),
        json={"appearance": "folded paper", "prompt": "noir prop"},
    )
    assert prop_version.status_code == 201

    # 道具台账要能回答「这是道具还是服装、归谁、外观取哪一版」，否则前端六类需求分不出来。
    prop_rows = client.get(f"/api/v1/projects/{project_id}/props", headers=_headers(admin))
    assert prop_rows.status_code == 200
    listed = [row for row in prop_rows.json()["data"] if row["id"] == prop_id][0]
    assert listed["type"] == "服装"
    assert listed["owner"] == "Lin"
    assert listed["look"] == "folded paper"
    assert listed["state"] == "第一集封面完好"
    assert listed["version"] == "v1"

    # 道具分类与归属也会填错，编辑档案要能改回「道具」并换归属人。
    prop_patch = client.patch(
        f"/api/v1/props/{prop_id}",
        headers=_headers(admin),
        json={
            "name": "Case File",
            "description": "Water damaged",
            "kind": "道具",
            "owner": "Su",
            "state": "第二集起封面裂开",
        },
    )
    assert prop_patch.status_code == 200, prop_patch.text
    prop_rows = client.get(f"/api/v1/projects/{project_id}/props", headers=_headers(admin))
    listed = [row for row in prop_rows.json()["data"] if row["id"] == prop_id][0]
    assert listed["type"] == "道具"
    assert listed["owner"] == "Su"
    assert listed["state"] == "第二集起封面裂开"

    storyboard = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=_headers(admin),
        json={"version_number": 1},
    )
    assert storyboard.status_code == 201
    storyboard_id = storyboard.json()["data"]["id"]

    shot = client.post(
        f"/api/v1/storyboards/{storyboard_id}/shots",
        headers=_headers(admin),
        json={
            "shot_number": 1,
            "scene_id": production_scene_id,
            "shot_size": "wide",
            "description": "Harbor establishing shot",
            "vfx_note": "Rain streaks on glass",
            "ambience_note": "Distant thunder",
        },
    )
    assert shot.status_code == 201, shot.text
    shot_id = shot.json()["data"]["id"]
    assert shot.json()["data"]["vfx_note"] == "Rain streaks on glass"
    assert shot.json()["data"]["ambience_note"] == "Distant thunder"

    duplicate_shot = client.post(
        f"/api/v1/storyboards/{storyboard_id}/shots",
        headers=_headers(admin),
        json={"shot_number": 1, "description": "Duplicate"},
    )
    assert duplicate_shot.status_code == 409

    contract_v1 = client.post(
        f"/api/v1/shots/{shot_id}/contracts",
        headers=_headers(admin),
        json={"payload": {"duration_seconds": 5, "camera": "static"}},
    )
    assert contract_v1.status_code == 201
    assert contract_v1.json()["data"]["version_number"] == 1

    contract_v2 = client.post(
        f"/api/v1/shots/{shot_id}/contracts",
        headers=_headers(admin),
        json={"payload": {"duration_seconds": 8, "camera": "slow_push"}},
    )
    assert contract_v2.status_code == 201
    assert contract_v2.json()["data"]["version_number"] == 2

    contracts = client.get(f"/api/v1/shots/{shot_id}/contracts", headers=_headers(admin))
    assert [row["payload"]["duration_seconds"] for row in contracts.json()["data"]] == [5, 8]

    audit = client.get(
        "/api/v1/audit-logs", headers=_headers(admin), params={"action": "shot.contract_created"}
    )
    assert audit.status_code == 200
    assert len(audit.json()["data"]) == 2


def test_creation_domain_denies_non_project_members(client, admin):
    project = _create_project(client, admin)
    project_id = project["record_id"]

    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={"code": "outsider", "name": "Outsider", "permissions": ["project.read"]},
    ).json()["data"]
    email = f"outsider-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    created = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Outsider",
            "password": password,
            "role_ids": [role["id"]],
        },
    )
    assert created.status_code == 201, created.text

    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]["access_token"]
    outsider_headers = {"Authorization": f"Bearer {token}"}

    denied = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=outsider_headers,
        json={"episode_number": 2, "title": "Sneaky"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

    listed = client.get(f"/api/v1/projects/{project_id}/episodes", headers=outsider_headers)
    assert listed.status_code == 403

    # The outsider cannot reach an episode through a guessed identifier either.
    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "Real"},
    ).json()["data"]
    episode_read = client.get(f"/api/v1/episodes/{episode['id']}", headers=outsider_headers)
    assert episode_read.status_code == 403



def test_shot_cannot_reference_scene_from_another_project(client, admin):
    project_a = _create_project(client, admin)
    project_b = _create_project(client, admin)
    episode = client.post(
        f"/api/v1/projects/{project_a['record_id']}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "Project A episode"},
    ).json()["data"]
    storyboard = client.post(
        f"/api/v1/episodes/{episode['id']}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1},
    ).json()["data"]
    scene = client.post(
        f"/api/v1/projects/{project_b['record_id']}/scenes",
        headers=admin["headers"],
        json={"name": "Private Project B location"},
    ).json()["data"]
    character = client.post(
        f"/api/v1/projects/{project_b['record_id']}/characters",
        headers=admin["headers"],
        json={"name": "Private Project B character"},
    ).json()["data"]

    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"creation-member-{uuid.uuid4().hex[:8]}",
            "name": "Creation member",
            "permissions": ["project.read", "creation.write"],
        },
    ).json()["data"]
    email = f"creation-member-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    user = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Project A creator",
            "password": password,
            "role_ids": [role["id"]],
        },
    ).json()["data"]
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).json()["data"]["access_token"]
    member_headers = {"Authorization": f"Bearer {token}"}
    membership = client.post(
        f"/api/v1/projects/{project_a['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": user["id"], "project_role": "artist"},
    )
    assert membership.status_code == 201, membership.text

    foreign_character = client.get(
        f"/api/v1/characters/{character['id']}", headers=member_headers
    )
    assert foreign_character.status_code == 403
    foreign_version = client.post(
        f"/api/v1/characters/{character['id']}/versions",
        headers=member_headers,
        json={"appearance": "attempted cross-project change"},
    )
    assert foreign_version.status_code == 403

    response = client.post(
        f"/api/v1/storyboards/{storyboard['id']}/shots",
        headers=member_headers,
        json={"shot_number": 1, "scene_id": scene["id"], "description": "Cross-project ref"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


def test_character_profile_is_created_listed_and_deleted(client, admin):
    project = _create_project(client, admin)
    project_id = project["record_id"]

    created = client.post(
        f"/api/v1/projects/{project_id}/characters",
        headers=_headers(admin),
        json={
            "name": "顾沉",
            "role": "主角",
            "age": "29",
            "appearance": "窄脸、短发、右眉浅疤",
            "costume": "深灰风衣",
            "goal": "查清港口旧案",
        },
    )
    assert created.status_code == 201, created.text
    character = created.json()["data"]
    assert character["role"] == "主角"
    assert character["age"] == "29"
    assert character["appearance"] == "窄脸、短发、右眉浅疤"
    assert character["costume"] == "深灰风衣"
    assert character["goal"] == "查清港口旧案"
    assert character["status"] == "草稿"
    assert character["version_count"] == 0

    duplicate = client.post(
        f"/api/v1/projects/{project_id}/characters",
        headers=_headers(admin),
        json={"name": "顾沉", "role": "配角"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CONFLICT"

    listing = client.get(f"/api/v1/projects/{project_id}/characters", headers=_headers(admin))
    assert listing.status_code == 200, listing.text
    assert [row["id"] for row in listing.json()["data"]] == [character["id"]]

    # 摘要聚合直接带人物档案，创作工作台不必再单独取一次
    summary = client.get(f"/api/v1/projects/{project_id}/summary", headers=_headers(admin))
    assert summary.status_code == 200, summary.text
    names = [row["name"] for row in summary.json()["data"]["characters"]]
    assert names == ["顾沉"]

    removed = client.delete(f"/api/v1/characters/{character['id']}", headers=_headers(admin))
    assert removed.status_code == 200, removed.text
    assert removed.json()["data"]["deleted"] is True
    detail = client.get(f"/api/v1/characters/{character['id']}", headers=_headers(admin))
    assert detail.status_code == 404

    again = client.delete(f"/api/v1/characters/{character['id']}", headers=_headers(admin))
    assert again.status_code == 404


def test_character_delete_is_denied_for_non_project_members(client, admin):
    project = _create_project(client, admin)
    character = client.post(
        f"/api/v1/projects/{project['record_id']}/characters",
        headers=_headers(admin),
        json={"name": "苏眠", "role": "对手"},
    ).json()["data"]

    role = client.post(
        "/api/v1/roles",
        headers=_headers(admin),
        json={
            "code": f"char-reader-{uuid.uuid4().hex[:6]}",
            "name": "Reader",
            "permissions": ["project.read", "creation.write"],
        },
    ).json()["data"]
    email = f"char-outsider-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    client.post(
        "/api/v1/users",
        headers=_headers(admin),
        json={
            "email": email,
            "full_name": "Outsider",
            "password": password,
            "role_ids": [role["id"]],
        },
    )
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    denied = client.delete(f"/api/v1/characters/{character['id']}", headers=headers)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"


def test_project_shot_list_takes_latest_storyboard(client, admin):
    project = _create_project(client, admin)
    project_id = project["record_id"]
    episode = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=_headers(admin),
        json={"episode_number": 1, "title": "第一集"},
    ).json()["data"]
    first = client.post(
        f"/api/v1/episodes/{episode['id']}/storyboards",
        headers=_headers(admin),
        json={"version_number": 1},
    ).json()["data"]
    client.post(
        f"/api/v1/storyboards/{first['id']}/shots",
        headers=_headers(admin),
        json={"shot_number": 1, "shot_size": "wide", "description": "旧版镜头"},
    )
    second = client.post(
        f"/api/v1/episodes/{episode['id']}/storyboards",
        headers=_headers(admin),
        json={"version_number": 2},
    ).json()["data"]
    client.post(
        f"/api/v1/storyboards/{second['id']}/shots",
        headers=_headers(admin),
        json={"shot_number": 1, "shot_size": "medium", "description": "新版镜头"},
    )
    client.post(
        f"/api/v1/storyboards/{second['id']}/shots",
        headers=_headers(admin),
        json={"shot_number": 2, "shot_size": "close_up", "description": "新版特写"},
    )

    listed = client.get(
        f"/api/v1/projects/{project_id}/shots", headers=_headers(admin)
    )
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    assert [row["desc"] for row in rows] == ["新版镜头", "新版特写"]
    assert rows[0]["frame"] == "中景"
    assert rows[1]["frame"] == "近景"
    assert rows[0]["project"] == project["id"]
    assert rows[0]["ep"] == 1
    assert rows[0]["no"] == "SH-01"

    filtered = client.get(
        f"/api/v1/projects/{project_id}/shots?status=draft", headers=_headers(admin)
    )
    assert len(filtered.json()["data"]) == 2


def _transition(client: TestClient, admin: dict, project_id: str, action: str) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/transitions",
        headers=_headers(admin),
        json={"action": action},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_creative_brief_and_plans_feed_project_summary(client, admin):
    project = _create_project(client, admin)
    project_id = project["record_id"]

    brief = client.post(
        "/api/v1/briefs",
        headers=_headers(admin),
        json={
            "project": project["id"],
            "genre": "都市复仇",
            "audience": "女性向",
            "style": "冷色调悬疑",
            "constraints": "单集两分钟，首集必须完成身份反转",
            "duration": "2 分钟",
            "ratio": "9:16",
            "language": "中文",
            "mode": "原始创意",
            "note": "从一句创意扩写",
        },
    )
    assert brief.status_code == 201, brief.text
    brief_data = brief.json()["data"]
    assert brief_data["id"] == f"BR-{project['id']}-001"
    assert brief_data["status"] == "已确认"

    generated = client.post(
        "/api/v1/creative-plans/generate",
        headers=_headers(admin),
        json={"project": project["id"], "idea": "被顶替身份的女主回到婚礼现场", "count": 3},
    )
    assert generated.status_code == 201, generated.text
    payload = generated.json()
    assert payload["meta"]["engine"] == "规则拼装"
    plans = payload["data"]
    assert len(plans) == 3
    assert [row["id"] for row in plans] == [
        f"CP-{project['id']}-001",
        f"CP-{project['id']}-002",
        f"CP-{project['id']}-003",
    ]
    assert plans[0]["title"].startswith("被顶替身份的女主回到婚礼现场")
    assert plans[0]["score"] > plans[1]["score"] > plans[2]["score"]
    assert all(row["chosen"] is False for row in plans)

    # 摘要一次下发方案，创作工作台不再单独取一次。
    summary = client.get(f"/api/v1/projects/{project_id}/summary", headers=_headers(admin))
    assert summary.status_code == 200, summary.text
    listed = summary.json()["data"]["creativePlans"]
    assert [row["id"] for row in listed] == [row["id"] for row in plans]

    chosen = client.post(
        f"/api/v1/creative-plans/{plans[1]['id']}/select",
        headers=_headers(admin),
        json={"project": project["id"]},
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["data"]["chosen"] is True

    # 换选后旧方案自动作废，项目内只保留一个已选定。
    again = client.post(
        "/api/v1/creative-plans/generate",
        headers=_headers(admin),
        json={"project": project_id, "idea": "同一创意再生成一批", "count": 2},
    )
    assert again.status_code == 201, again.text
    new_code = again.json()["data"][0]["id"]
    switched = client.post(
        f"/api/v1/creative-plans/{new_code}/select",
        headers=_headers(admin),
        json={"project": project_id},
    )
    assert switched.status_code == 200, switched.text
    summary_after = client.get(
        f"/api/v1/projects/{project_id}/summary", headers=_headers(admin)
    ).json()["data"]["creativePlans"]
    assert [row["id"] for row in summary_after if row["chosen"]] == [new_code]

    missing = client.post(
        "/api/v1/creative-plans/CP-UNKNOWN-999/select",
        headers=_headers(admin),
        json={"project": project["id"]},
    )
    assert missing.status_code == 404


def test_blank_script_is_created_and_reviewed_in_one_call(client, admin):
    project = _create_project(client, admin)
    for action in ("start", "confirmBrief", "submitScript"):
        _transition(client, admin, project["record_id"], action)

    blank = client.post(
        "/api/v1/scripts/blank",
        headers=_headers(admin),
        json={"project": project["id"], "note": "第一场：雨夜，天台。"},
    )
    assert blank.status_code == 201, blank.text
    data = blank.json()["data"]
    assert data["title"] == "第 1 集 剧本"
    assert data["version"]["version_number"] == 1
    assert data["version"]["content"] == "第一场：雨夜，天台。"
    assert data["project"] == project["id"]

    reviewed = client.post(
        f"/api/v1/scripts/{data['id']}/review",
        headers=_headers(admin),
        json={"result": "通过", "note": "全剧审核门禁通过"},
    )
    assert reviewed.status_code == 200, reviewed.text
    result = reviewed.json()["data"]
    assert result["review"]["decision"] == "approve"
    assert result["transition"]["project"]["status"] == "生产准备中"

    # 同一剧本只允许审核一次，重复提交返回 409。
    repeated = client.post(
        f"/api/v1/scripts/{data['id']}/review",
        headers=_headers(admin),
        json={"result": "退回", "note": "重复审核"},
    )
    assert repeated.status_code == 409

def test_episode_can_be_renamed_and_blank_title_is_rejected(client, admin):
    project = _create_project(client, admin)
    project_id = project["record_id"]
    created = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=_headers(admin),
        json={"episode_number": 1, "title": "第 1 集"},
    )
    assert created.status_code == 201, created.text
    episode_id = created.json()["data"]["id"]

    renamed = client.patch(
        f"/api/v1/episodes/{episode_id}",
        headers=_headers(admin),
        json={"title": "  雨夜重逢  ", "synopsis": "开场十分钟交代两个人的旧账。"},
    )
    assert renamed.status_code == 200, renamed.text
    data = renamed.json()["data"]
    assert data["title"] == "雨夜重逢"
    assert data["synopsis"] == "开场十分钟交代两个人的旧账。"
    assert data["episode_number"] == 1

    blank = client.patch(
        f"/api/v1/episodes/{episode_id}", headers=_headers(admin), json={"title": "   "}
    )
    assert blank.status_code == 422
    assert blank.json()["error"]["message"] == "分集标题不能为空"

    empty = client.patch(f"/api/v1/episodes/{episode_id}", headers=_headers(admin), json={})
    assert empty.status_code == 422
    assert empty.json()["error"]["message"] == "没有要改的字段"

    missing = client.patch(
        f"/api/v1/episodes/{uuid.uuid4()}", headers=_headers(admin), json={"title": "无此集"}
    )
    assert missing.status_code == 404

def test_episode_list_counts_scenes_and_shots_from_latest_versions(client, admin):
    """分集清单的「场次」「镜头」按最新剧本版本与最新分镜版本统计，旧版本不重复计入。"""
    project = _create_project(client, admin)
    project_id = project["record_id"]
    created = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=_headers(admin),
        json={"episode_number": 1, "title": "第 1 集"},
    )
    episode_id = created.json()["data"]["id"]

    # 还没剧本、还没分镜：两项留空，不写零。
    fresh = client.get(f"/api/v1/projects/{project_id}/episodes", headers=_headers(admin))
    assert fresh.json()["data"][0]["scenes"] is None
    assert fresh.json()["data"][0]["shots"] is None

    script = client.post(
        f"/api/v1/episodes/{episode_id}/scripts", headers=_headers(admin), json={"title": "一稿"}
    )
    script_id = script.json()["data"]["id"]
    first = client.post(
        f"/api/v1/scripts/{script_id}/versions",
        headers=_headers(admin),
        json={"content": "一稿正文"},
    )
    second = client.post(
        f"/api/v1/scripts/{script_id}/versions",
        headers=_headers(admin),
        json={"content": "二稿正文"},
    )
    first_version_id = first.json()["data"]["id"]
    second_version_id = second.json()["data"]["id"]
    for version_id, count in ((first_version_id, 4), (second_version_id, 2)):
        for number in range(1, count + 1):
            made = client.post(
                f"/api/v1/script-versions/{version_id}/scenes",
                headers=_headers(admin),
                json={"scene_number": number, "location": f"场景 {number}"},
            )
            assert made.status_code == 201, made.text

    board = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=_headers(admin),
        json={"version_number": 1},
    )
    board_id = board.json()["data"]["id"]
    for number in (1, 2, 3):
        made = client.post(
            f"/api/v1/storyboards/{board_id}/shots",
            headers=_headers(admin),
            json={"shot_number": number, "description": f"镜头 {number}"},
        )
        assert made.status_code == 201, made.text

    listed = client.get(f"/api/v1/projects/{project_id}/episodes", headers=_headers(admin))
    row = listed.json()["data"][0]
    assert row["scenes"] == 2
    assert row["shots"] == 3

    single = client.get(f"/api/v1/episodes/{episode_id}", headers=_headers(admin))
    assert single.json()["data"]["scenes"] == 2
    assert single.json()["data"]["shots"] == 3


def _qc_project(client: TestClient, admin: dict, *, episodes: int = 2) -> str:
    response = client.post(
        "/api/v1/projects",
        headers=_headers(admin),
        json={
            "code": f"qc-{uuid.uuid4().hex[:6]}",
            "name": "质检结论回填项目",
            "episodes": episodes,
            "ratio": "9:16",
        },
    )
    assert response.status_code == 201, response.text
    project_id = response.json()["data"]["record_id"]
    # 项目上的集数是规划值，分集行要一集一集建出来，清单里才有可回填的行。
    for number in range(1, episodes + 1):
        made = client.post(
            f"/api/v1/projects/{project_id}/episodes",
            headers=_headers(admin),
            json={"episode_number": number, "title": f"第 {number} 集"},
        )
        assert made.status_code == 201, made.text
    return project_id


def _qc_run(client: TestClient, admin: dict, db_session, project_id: str, payload: dict) -> dict:
    from app.domains.projects.models import Project

    row = db_session.get(Project, uuid.UUID(project_id))
    row.status = "质量检测中"
    db_session.commit()
    response = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=_headers(admin),
        json={"checks": [], "note": "分集清单回填用例", **payload},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _qc_rows(client: TestClient, admin: dict, project_id: str) -> dict[int, dict]:
    listed = client.get(f"/api/v1/projects/{project_id}/episodes", headers=_headers(admin))
    assert listed.status_code == 200, listed.text
    return {row["episode_number"]: row for row in listed.json()["data"]}


def test_episode_rows_carry_latest_single_episode_quality(client, admin, db_session):
    project_id = _qc_project(client, admin)
    rows = _qc_rows(client, admin, project_id)
    # 没跑过质检时回空值，页面才有依据显示「未开始」。
    assert rows[1]["qc"] is None
    assert rows[1]["qcAt"] is None

    _qc_run(
        client,
        admin,
        db_session,
        project_id,
        {"level": "单集级", "object": "第 1 集成片", "version": "EP1 v1"},
    )
    assert _qc_rows(client, admin, project_id)[1]["qc"] == "PASS"

    _qc_run(
        client,
        admin,
        db_session,
        project_id,
        {
            "level": "单集级",
            "object": "第 1 集成片",
            "version": "EP1 v2",
            "checks": [{"rule_code": "Q-E01", "status": "FAIL", "location": "第 1 集 00:12"}],
        },
    )
    rows = _qc_rows(client, admin, project_id)
    # 同一集跑第二遍，列上要跟着换成最新那份结论。
    assert rows[1]["qc"] == "FAIL"
    assert rows[1]["qcAt"]
    # 第 2 集还没跑过，仍为空；整剧级报告不参与逐集回填。
    assert rows[2]["qc"] is None
    _qc_run(
        client,
        admin,
        db_session,
        project_id,
        {"level": "整剧级", "object": "整剧 整剧级", "version": "全剧 v1"},
    )
    assert _qc_rows(client, admin, project_id)[2]["qc"] is None


def test_episode_single_read_matches_list_quality(client, admin, db_session):
    project_id = _qc_project(client, admin, episodes=1)
    rows = _qc_rows(client, admin, project_id)
    episode_id = rows[1]["id"]
    _qc_run(
        client,
        admin,
        db_session,
        project_id,
        {"level": "单集级", "object": "第 1 集成片", "version": "EP1 v1"},
    )
    single = client.get(f"/api/v1/episodes/{episode_id}", headers=_headers(admin))
    assert single.status_code == 200, single.text
    assert single.json()["data"]["qc"] == "PASS"
