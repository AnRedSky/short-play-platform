"""S6·DLV-14：质检规则参数化、版本化与生效范围。"""

import uuid

from app.domains.projects.models import Project


def _project_in_quality(client, admin, db_session) -> dict:
    code = f"rv-{uuid.uuid4().hex[:6]}"
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "name": "Rule Versioning", "budget": 80},
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    project["code"] = code
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = "质量检测中"
    db_session.commit()
    return project


def _rule(client, admin, code):
    rows = client.get("/api/v1/quality/rules?all=true", headers=admin["headers"])
    assert rows.status_code == 200, rows.text
    return next(row for row in rows.json()["data"] if row["code"] == code)


def _patch(client, admin, code, payload):
    return client.patch(
        f"/api/v1/quality/rules/{code}", headers=admin["headers"], json=payload
    )


def _run(client, admin, project_id, level="单集级", version="v1"):
    return client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={"level": level, "version": version, "note": "规则快照"},
    )


def test_adjusting_a_rule_creates_a_new_version_and_keeps_history(client, admin):
    before = _rule(client, admin, "Q-E02")
    assert before["severity"] == "warning"
    assert before["params"] == {}
    assert before["scope"] == []

    response = _patch(
        client,
        admin,
        "Q-E02",
        {
            "severity": "blocker",
            "params": {"字幕最短显示秒数": 1.2},
            "note": "字幕闪屏投诉后上调为阻断级",
        },
    )
    assert response.status_code == 200, response.text
    after = response.json()["data"]
    assert after["version"] == before["version"] + 1
    assert after["severity"] == "blocker"
    assert after["params"] == {"字幕最短显示秒数": 1.2}
    assert after["updatedAt"]

    versions = client.get(
        "/api/v1/quality/rules/Q-E02/versions", headers=admin["headers"]
    )
    assert versions.status_code == 200, versions.text
    latest = versions.json()["data"][0]
    assert latest["version"] == after["version"]
    assert latest["severity"] == "blocker"
    assert latest["note"] == "字幕闪屏投诉后上调为阻断级"
    assert set(latest["changedFields"]) == {"severity", "params"}
    assert latest["at"]


def test_rule_change_without_difference_is_rejected(client, admin):
    current = _rule(client, admin, "Q-E03")
    response = _patch(
        client,
        admin,
        "Q-E03",
        {"severity": current["severity"], "description": current["description"]},
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "没有任何改动" in response.text


def test_unknown_severity_and_scope_are_rejected(client, admin):
    severity = _patch(client, admin, "Q-E04", {"severity": "不存在的级别"})
    assert severity.status_code == 422, severity.text

    scope = _patch(client, admin, "Q-E04", {"scope": ["不存在的层级"]})
    assert scope.status_code == 422, scope.text

    missing = _patch(client, admin, "Q-Z99", {"severity": "blocker"})
    assert missing.status_code == 404, missing.text


def test_report_keeps_the_rule_snapshot_it_was_generated_with(client, admin, db_session):
    project = _project_in_quality(client, admin, db_session)
    first = _run(client, admin, project["record_id"], version="EP01 v1")
    assert first.status_code == 201, first.text
    report = first.json()["data"]
    assert report["ruleCount"] == len(report["rules"]) == 4
    frozen = {row["code"]: row["version"] for row in report["rules"]}
    assert report["rulesetVersion"] == max(frozen.values())

    adjust = _patch(client, admin, "Q-E01", {"params": {"跳接容忍帧数": 2}})
    assert adjust.status_code == 200, adjust.text

    reread = client.get(
        f"/api/v1/quality-reports?project={project['code']}", headers=admin["headers"]
    )
    stored = next(row for row in reread.json()["data"] if row["id"] == report["id"])
    assert {row["code"]: row["version"] for row in stored["rules"]} == frozen
    assert stored["rulesetVersion"] == report["rulesetVersion"]

    second = _run(client, admin, project["record_id"], version="EP01 v2")
    assert second.status_code == 201, second.text
    fresh = second.json()["data"]
    assert fresh["rulesetVersion"] > report["rulesetVersion"]
    assert {row["code"]: row["version"] for row in fresh["rules"]}["Q-E01"] == frozen["Q-E01"] + 1


def test_scope_extends_a_rule_to_another_level(client, admin, db_session):
    adjust = _patch(client, admin, "Q-E02", {"scope": ["整剧级"]})
    assert adjust.status_code == 200, adjust.text
    assert adjust.json()["data"]["scope"] == ["整剧级"]

    whole = client.get("/api/v1/quality/rules?level=整剧级", headers=admin["headers"])
    assert whole.status_code == 200, whole.text
    codes = [row["code"] for row in whole.json()["data"]]
    assert "Q-E02" in codes
    assert codes.count("Q-W01") == 1

    project = _project_in_quality(client, admin, db_session)
    report = _run(client, admin, project["record_id"], level="整剧级", version="SERIES v2")
    assert report.status_code == 201, report.text
    data = report.json()["data"]
    assert data["items"] == 5
    assert "Q-E02" in [row["code"] for row in data["rules"]]

    disabled = _patch(client, admin, "Q-E02", {"enabled": False})
    assert disabled.status_code == 200, disabled.text
    still_listed = client.get("/api/v1/quality/rules?all=true", headers=admin["headers"])
    assert "Q-E02" in [row["code"] for row in still_listed.json()["data"]]
    only_enabled = client.get("/api/v1/quality/rules?level=整剧级", headers=admin["headers"])
    assert "Q-E02" not in [row["code"] for row in only_enabled.json()["data"]]
