"""SUP-06 / VID-10 / SUP-11：演示模板下线、生产隐藏演示供应商、未集成能力显式拒绝。"""

import uuid
from types import SimpleNamespace

import pytest

from app.domains.generation import service as generation_service
from app.domains.models import service as models_service
from app.domains.workflow import service as workflow_service
from app.domains.workflow.constants import DEFAULT_TEMPLATE
from app.infrastructure.providers.base import Capability
from app.public.exceptions import AppError


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"dm-{uuid.uuid4().hex[:6]}", "title": "Demo Removal"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_default_template_names_no_provider_or_model():
    for node in DEFAULT_TEMPLATE["nodes"]:
        payload = node["payload"]
        assert "model_code" not in payload
        assert "provider_code" not in payload
        assert payload["capability"]


def test_template_run_fails_fast_when_capability_is_not_integrated(client, admin, db_session):
    project = _project(client, admin)
    workflow, _ = workflow_service.get_or_create_workflow(
        db_session, uuid.UUID(project["record_id"])
    )
    definition = {
        "nodes": [
            {
                "key": "dub",
                "type": "generation",
                "depends_on": [],
                "payload": {"capability": "asr", "prompt": "transcribe"},
            }
        ]
    }
    workflow_service.add_workflow_version(db_session, workflow, definition)
    db_session.commit()

    with pytest.raises(AppError) as error:
        workflow_service.create_run(
            db_session,
            project_id=uuid.UUID(project["record_id"]),
            idempotency_key=uuid.uuid4().hex,
            triggered_by=None,
        )
    assert error.value.code == "CAPABILITY_NOT_INTEGRATED"
    assert error.value.details["capability"] == "asr"
    assert error.value.details["degrade_policy"] == "forbidden"


def test_unintegrated_capability_is_refused_at_submission(client, admin):
    project = _project(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/generation/tasks",
        headers={**admin["headers"], "Idempotency-Key": uuid.uuid4().hex},
        json={"capability": "asr", "prompt": "transcribe", "model_code": "", "provider_code": ""},
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "CAPABILITY_NOT_INTEGRATED"


def test_demo_provider_is_forbidden_in_production(monkeypatch, client, admin, db_session):
    project = _project(client, admin)
    monkeypatch.setattr(
        models_service,
        "get_settings",
        lambda: SimpleNamespace(mock_providers_enabled=False, is_production=True),
    )
    with pytest.raises(AppError) as error:
        generation_service.create_task(
            db_session,
            project_id=uuid.UUID(project["record_id"]),
            capability=Capability.TEXT_GENERATION,
            prompt="hi",
            parameters={},
            model_code="mock-text-1",
            provider_code="mock",
            idempotency_key=uuid.uuid4().hex,
            requested_by=None,
        )
    assert error.value.code == "DEMO_ARTIFACT_FORBIDDEN"
    assert error.value.status_code == 409


def test_production_hides_demo_providers_and_profiles(client, admin, db_session, monkeypatch):
    from app.domains.models.models import ModelProfile, ModelProviderConfig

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
            code="MP-DEMO",
            provider_id=provider.id,
            model_id="mock-text-1",
            capability="text_generation",
        )
    )
    db_session.commit()

    listed = client.get("/api/v1/providers", headers=admin["headers"]).json()["data"]
    assert any(row["code"] == "mock" for row in listed), "测试环境仍需可见，便于联调"

    monkeypatch.setattr(
        models_service,
        "get_settings",
        lambda: SimpleNamespace(mock_providers_enabled=False, is_production=True),
    )
    listed = client.get("/api/v1/providers", headers=admin["headers"]).json()["data"]
    assert not any(row["code"] == "mock" for row in listed)
    profiles = client.get("/api/v1/model-profiles", headers=admin["headers"]).json()["data"]
    assert not any(row["code"] == "MP-DEMO" for row in profiles)
    assert project["record_id"]
