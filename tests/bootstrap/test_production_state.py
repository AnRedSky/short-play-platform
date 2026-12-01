"""DAT-07：生产态扫描与演示数据清理可重复执行。"""

import uuid

from scripts.check_production_state import apply_fixes, scan

from app.domains.models.models import ModelProfile, ModelProviderConfig
from app.domains.workflow import service as workflow_service


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"ps-{uuid.uuid4().hex[:6]}", "title": "Production State"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_scan_finds_and_cleanup_removes_demo_artifacts(client, admin, db_session):
    project = _project(client, admin)
    organization_id = uuid.UUID(admin["organization_id"])
    provider = ModelProviderConfig(
        organization_id=organization_id, code="mock", name="内置演示", adapter="mock"
    )
    db_session.add(provider)
    db_session.flush()
    db_session.add(
        ModelProfile(
            organization_id=organization_id,
            code="MP-MOCK",
            provider_id=provider.id,
            model_id="mock-text-1",
            capability="text_generation",
        )
    )
    workflow, _ = workflow_service.get_or_create_workflow(
        db_session, uuid.UUID(project["record_id"])
    )
    workflow_service.add_workflow_version(
        db_session,
        workflow,
        {
            "nodes": [
                {
                    "key": "legacy",
                    "type": "generation",
                    "depends_on": [],
                    "payload": {
                        "capability": "text_generation",
                        "prompt": "legacy node",
                        "provider_code": "mock",
                        "model_code": "mock-text-1",
                    },
                }
            ]
        },
    )
    db_session.commit()

    report = scan(db_session)
    assert "mock" in report["demo_providers"]
    assert "MP-MOCK" in report["demo_model_profiles"]
    assert report["counts"]["workflow_versions"] >= 1

    result = apply_fixes(db_session)
    db_session.commit()
    assert result["removed_providers"] >= 1
    assert result["removed_model_profiles"] >= 1
    assert result["rewritten_workflow_versions"] >= 1

    after = scan(db_session)
    assert after["demo_providers"] == []
    assert after["demo_model_profiles"] == []
    assert after["counts"]["workflow_versions"] == 0

    second = apply_fixes(db_session)
    db_session.commit()
    assert second["removed_providers"] == 0
    assert second["removed_model_profiles"] == 0
    assert second["rewritten_workflow_versions"] == 0


def test_cleanup_leaves_an_audit_trail(client, admin, db_session):
    from sqlalchemy import select

    from app.domains.audit.models import AuditLog

    project = _project(client, admin)
    organization_id = uuid.UUID(admin["organization_id"])
    provider = ModelProviderConfig(
        organization_id=organization_id, code="mock", name="内置演示", adapter="mock"
    )
    db_session.add(provider)
    db_session.commit()

    apply_fixes(db_session)
    db_session.commit()

    logs = list(
        db_session.scalars(
            select(AuditLog).where(AuditLog.action == "system.demo_artifact.cleanup")
        )
    )
    assert logs, "清理动作必须留痕"
    assert logs[0].details["removed_providers"] >= 1
    assert project["record_id"]
