"""DLV-11 整剧质检聚合：逐集最新结论、规则按集命中、同角色跨集问题归并。"""

import uuid

from app.domains.projects.models import Project


def _project(client, admin, *, episodes: int) -> str:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"DLV11-{uuid.uuid4().hex[:6]}",
            "name": "整剧质检验收项目",
            "episodes": episodes,
            "ratio": "9:16",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["record_id"]


def _in_check(db_session, project_id) -> None:
    row = db_session.get(Project, uuid.UUID(project_id))
    row.status = "质量检测中"
    db_session.commit()


def _run(client, admin, db_session, project_id, episode: int, *, level="单集级", checks=None):
    _in_check(db_session, project_id)
    response = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={
            "level": level,
            "object": f"整剧 {level}" if episode == 0 else f"第 {episode} 集成片",
            "version": f"EP{episode} v1" if episode else "全剧 v1",
            "checks": checks or [],
            "note": "整剧聚合用例",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _report(client, admin, project_id):
    response = client.get(
        f"/api/v1/projects/{project_id}/quality/series-report", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_series_report_covers_every_episode_and_flags_missing(client, admin, db_session):
    project_id = _project(client, admin, episodes=3)
    _run(client, admin, db_session, project_id, 1)
    _run(
        client,
        admin,
        db_session,
        project_id,
        2,
        checks=[{"rule_code": "Q-E01", "status": "FAIL", "location": "第 2 集 03:12"}],
    )

    report = _report(client, admin, project_id)
    assert report["result"] == "FAIL"
    assert report["resultLabel"] == "未通过"
    assert report["totals"]["episodes"] == 3
    assert report["totals"]["covered"] == 2
    assert report["totals"]["pass"] == 1
    assert report["totals"]["fail"] == 1
    assert report["totals"]["missing"] == 1
    assert report["missingEpisodes"] == [3]

    episodes = {row["episode"]: row for row in report["episodes"]}
    assert episodes[1]["resultLabel"] == "通过"
    assert episodes[2]["resultLabel"] == "未通过"
    assert episodes[3]["report"] is None
    assert episodes[3]["resultLabel"] == "未质检"

    assert [row["rule"] for row in report["rules"]] == ["Q-E01"]
    rule = report["rules"][0]
    assert rule["episodes"] == [2]
    assert rule["episodeCount"] == 1
    assert rule["blocking"] == 1
    assert "第 2 集" in rule["episodesText"]

    assert any("第 3 集" in hint for hint in report["hints"])
    assert "未通过" in report["conclusion"]


def test_rerun_on_same_episode_keeps_only_the_latest_conclusion(client, admin, db_session):
    project_id = _project(client, admin, episodes=1)
    _run(
        client,
        admin,
        db_session,
        project_id,
        1,
        checks=[{"rule_code": "Q-E01", "status": "FAIL", "location": "第 1 集 结尾"}],
    )
    _run(client, admin, db_session, project_id, 1)

    report = _report(client, admin, project_id)
    assert report["result"] == "PASS"
    assert report["totals"]["covered"] == 1
    assert report["totals"]["pass"] == 1
    assert report["totals"]["issues"] == 0
    assert report["rules"] == []
    assert report["missingEpisodes"] == []
    assert len(report["episodes"]) == 1


def test_character_issues_merge_across_episodes(client, admin, db_session):
    project_id = _project(client, admin, episodes=3)
    created = client.post(
        f"/api/v1/projects/{project_id}/characters",
        headers=admin["headers"],
        json={"name": "苏晚", "role": "主角", "appearance": "短发，右眉疤"},
    )
    assert created.status_code == 201, created.text

    _run(
        client,
        admin,
        db_session,
        project_id,
        episode=1,
        level="资产级",
        checks=[
            {
                "rule_code": "Q-A02",
                "status": "FAIL",
                "location": "第 1 集 苏晚 面部不可辨识",
            }
        ],
    )
    _run(
        client,
        admin,
        db_session,
        project_id,
        episode=2,
        level="资产级",
        checks=[
            {
                "rule_code": "Q-A02",
                "status": "REVIEW_REQUIRED",
                "location": "第 2 集 苏晚 服装色差",
            }
        ],
    )
    _run(
        client,
        admin,
        db_session,
        project_id,
        episode=3,
        level="资产级",
        checks=[
            {
                "rule_code": "Q-A02",
                "status": "REVIEW_REQUIRED",
                "location": "第 3 集 远景特写",
            }
        ],
    )

    report = _report(client, admin, project_id)
    assert len(report["characters"]) == 1
    merged = report["characters"][0]
    assert merged["character"] == "苏晚"
    assert merged["episodes"] == [1, 2]
    assert merged["episodesText"] == "第 1 集、第 2 集"
    assert merged["issueCount"] == 2
    assert merged["blocking"] == 1
    assert merged["level"] == "阻断"

    # 没点名角色的问题不硬塞给某个角色，单独计数并在提示里说明。
    assert any("未点名角色" in hint for hint in report["hints"])
    assert report["result"] == "FAIL"


def test_non_episode_level_reports_are_not_counted_as_episode_coverage(
    client, admin, db_session
):
    project_id = _project(client, admin, episodes=2)
    _run(client, admin, db_session, project_id, 0, level="整剧级")

    report = _report(client, admin, project_id)
    assert report["totals"]["covered"] == 0
    assert report["unscopedReports"] == 1
    assert report["missingEpisodes"] == [1, 2]
    assert report["result"] == "REVIEW_REQUIRED"
    assert any("非单集级报告" in hint for hint in report["hints"])


def test_unknown_project_returns_not_found(client, admin):
    response = client.get(
        f"/api/v1/projects/{uuid.uuid4()}/quality/series-report", headers=admin["headers"]
    )
    assert response.status_code == 404

def test_pending_final_review_is_review_required_not_fail(client, admin, monkeypatch):
    """「该集还没有通过的终审结论」是还没做终审，整剧结论应为待复核，与提示口径一致。"""
    from app.domains.quality import series as series_module

    project_id = _project(client, admin, episodes=1)
    monkeypatch.setattr(
        series_module.consistency_service,
        "audit_project",
        lambda db, project: [
            {
                "code": "CONSISTENCY_REVIEW",
                "level": "阻断",
                "episode": 1,
                "text": "该集还没有通过的终审结论",
            }
        ],
    )

    report = _report(client, admin, project_id)
    assert report["result"] == "REVIEW_REQUIRED"
    assert report["resultLabel"] == "待复核"
    assert report["totals"]["consistencyPending"] == 1
    assert report["totals"]["consistencyBlocking"] == 0
    assert report["consistency"][0]["level"] == "待复核"
    assert any("尚未通过终审" in hint for hint in report["hints"])
    assert "待终审 1" in report["conclusion"]


def test_real_consistency_blocker_still_fails_the_series(client, admin, monkeypatch):
    """交付包内容对不上属于真阻断，整剧结论仍是未通过。"""
    from app.domains.quality import series as series_module

    project_id = _project(client, admin, episodes=1)
    monkeypatch.setattr(
        series_module.consistency_service,
        "audit_project",
        lambda db, project: [
            {
                "code": "CONSISTENCY_CHECKSUM",
                "level": "阻断",
                "episode": 1,
                "text": "交付包与当前成片校验和不一致",
            }
        ],
    )

    report = _report(client, admin, project_id)
    assert report["result"] == "FAIL"
    assert report["totals"]["consistencyBlocking"] == 1
    assert report["totals"]["consistencyPending"] == 0
    assert report["consistency"][0]["level"] == "阻断"
