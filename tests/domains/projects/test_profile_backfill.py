"""S7·DAT-06：项目画像字段的历史回填与覆盖率。"""

import uuid

from app.domains.projects import profile_backfill
from app.domains.projects.models import Project


def _project(client, admin, *, code, title, summary, genre="", audience="", style="", duration=""):
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": code,
            "title": title,
            "summary": summary,
            "genre": genre,
            "audience": audience,
            "style": style,
            "duration": duration,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_brief_parser_picks_the_most_specific_word_and_normalizes_duration():
    parsed = profile_backfill.parse_brief(
        "都市悬疑短剧，面向青年女性，写实电影感画风，每集 3 分钟"
    )
    assert parsed["genre"] == "悬疑"
    assert parsed["audience"] == "青年"
    assert parsed["style"] == "电影感"
    assert parsed["duration"] == "每集 3 分钟"

    seconds = profile_backfill.parse_duration("竖屏微短剧，每集90秒")
    assert seconds == "每集 90 秒"
    per_episode = profile_backfill.parse_duration("12 分钟/集，共 24 集")
    assert per_episode == "每集 12 分钟"
    assert profile_backfill.parse_duration("时长待定") == ""
    # 解析不出就不返回该字段，绝不写空字符串占位。
    assert "style" not in profile_backfill.parse_brief("一个还没想清楚的项目")


def test_backfill_only_fills_blank_fields_and_is_idempotent(client, admin, db_session):
    tag = uuid.uuid4().hex[:6]
    legacy = _project(
        client,
        admin,
        code=f"bf-{tag}-1",
        title="旧项目甲",
        summary="古装悬疑，面向全龄观众，国风写实，每集 5 分钟",
    )
    partially = _project(
        client,
        admin,
        code=f"bf-{tag}-2",
        title="旧项目乙",
        summary="都市言情，面向女频，每集 2 分钟",
        genre="都市",
    )
    brand_new = _project(
        client,
        admin,
        code=f"bf-{tag}-3",
        title="新项目",
        summary="还没写简报",
        genre="科幻",
        audience="全龄",
        style="极简",
        duration="每集 1 分钟",
    )

    row = db_session.get(Project, uuid.UUID(legacy["record_id"]))
    assert row.genre == "" and row.duration == ""

    dry = profile_backfill.backfill(db_session, dry_run=True)
    assert dry["filledTotal"] >= 4
    db_session.refresh(row)
    assert row.genre == "", "预演不允许写库"

    result = profile_backfill.backfill(db_session)
    db_session.commit()
    db_session.refresh(row)
    assert row.genre == "悬疑"
    assert row.audience == "全龄"
    # 风格同长度时按词表顺序取更靠前的那一类（写实排在国风之前）。
    assert row.style == "写实"
    assert row.duration == "每集 5 分钟"

    kept = db_session.get(Project, uuid.UUID(partially["record_id"]))
    assert kept.genre == "都市", "已有画像不被解析结果覆盖"
    assert kept.audience == "女频"

    complete = db_session.get(Project, uuid.UUID(brand_new["record_id"]))
    assert complete.genre == "科幻"

    again = profile_backfill.backfill(db_session)
    db_session.commit()
    assert again["scanned"] >= result["scanned"]
    assert all(
        item["id"] not in {legacy["id"], partially["id"], brand_new["id"]}
        for item in again["projects"]
    ), "第二次回填不应再改动已补齐的项目"


def test_coverage_reports_rates_and_manual_list(client, admin, db_session):
    tag = uuid.uuid4().hex[:6]
    parsed = _project(
        client,
        admin,
        code=f"cv-{tag}-1",
        title="可解析项目",
        summary="科幻惊悚，面向男性向，赛博朋克画风，每集 4 分钟",
    )
    unparsed = _project(
        client,
        admin,
        code=f"cv-{tag}-2",
        title="无法解析项目",
        summary="先立项，简报后补",
    )
    profile_backfill.backfill(
        db_session,
        project_ids=[
            uuid.UUID(parsed["record_id"]),
            uuid.UUID(unparsed["record_id"]),
        ],
    )
    db_session.commit()

    response = client.get("/api/v1/projects/profile-coverage", headers=admin["headers"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total"] >= 2
    dims = {row["key"]: row for row in data["dimensions"]}
    assert set(dims) == {"genre", "audience", "style", "duration"}
    assert dims["genre"]["labeled"] + dims["genre"]["unlabeled"] == dims["genre"]["total"]
    manual_ids = {row["id"] for row in data["manual"]}
    assert unparsed["id"] in manual_ids
    assert parsed["id"] not in manual_ids
    missing = next(row for row in data["manual"] if row["id"] == unparsed["id"])["missing"]
    assert set(missing) == {"genre", "audience", "style", "duration"}


def test_coverage_respects_project_visibility(client, admin, db_session):
    tag = uuid.uuid4().hex[:6]
    hidden = _project(
        client,
        admin,
        code=f"cvp-{tag}",
        title="别人的项目",
        summary="未写简报",
    )
    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={"code": f"prof-{tag}", "name": "画像查看", "permissions": ["project.read"]},
    ).json()["data"]
    email = f"prof-{tag}@example.com"
    password = "MemberPassword1"
    payload = {
        "email": email,
        "full_name": "画像查看",
        "password": password,
        "role_ids": [role["id"]],
    }
    client.post("/api/v1/users", headers=admin["headers"], json=payload)
    tokens = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).json()["data"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    mine = client.get("/api/v1/projects/profile-coverage", headers=headers)
    assert mine.status_code == 200, mine.text
    assert hidden["id"] not in {row["id"] for row in mine.json()["data"]["manual"]}
