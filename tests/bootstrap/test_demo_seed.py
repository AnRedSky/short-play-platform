"""一键初始化脚本必须可重复执行，且只往真实业务表里写数据。"""

from sqlalchemy import func, select

from app.bootstrap.demo_seed import (
    DEMO_DEPARTMENTS,
    DEMO_ORGANIZATION,
    DEMO_PROJECT,
    DEMO_PROVIDER,
    DEMO_USERS,
    seed_demo_workspace,
)
from app.domains.models.models import ModelProviderConfig
from app.domains.organizations.models import Department, Organization, OrganizationMember
from app.domains.projects.models import Project, ProjectMember
from app.domains.users.models import User


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_seed_demo_workspace_builds_a_usable_environment(db_session) -> None:
    result = seed_demo_workspace(db_session)
    db_session.commit()

    organization = db_session.scalar(
        select(Organization).where(Organization.slug == DEMO_ORGANIZATION["slug"])
    )
    assert organization is not None
    assert result.organization_id == organization.id
    assert result.departments == len(DEMO_DEPARTMENTS)
    assert result.users == len(DEMO_USERS)
    assert result.providers == 1

    project = db_session.scalar(select(Project).where(Project.code == DEMO_PROJECT["code"]))
    assert project is not None
    assert project.organization_id == organization.id
    assert project.episodes == DEMO_PROJECT["brief"]["episodes"]
    assert result.project_id == project.id


def test_seed_demo_workspace_fills_the_production_line(db_session) -> None:
    """示例项目要够页面直接看：16 集、一份剧本、8 条镜头且计划已固化、状态在「生产中」。"""
    from app.domains.creation.models import Character, Episode, Script, Shot, Storyboard

    result = seed_demo_workspace(db_session)
    db_session.commit()

    assert result.episodes == DEMO_PROJECT["brief"]["episodes"]
    assert result.shots == 8
    assert _count(db_session, Episode) == DEMO_PROJECT["brief"]["episodes"]
    assert _count(db_session, Character) >= 2
    assert _count(db_session, Script) >= 1

    project = db_session.scalar(select(Project).where(Project.code == DEMO_PROJECT["code"]))
    assert project is not None and project.status == "生产中"

    storyboard = db_session.scalar(select(Storyboard))
    assert storyboard is not None and storyboard.locked_at is not None
    assert _count(db_session, Shot) == 8


def test_seed_demo_workspace_keeps_the_production_line_idempotent(db_session) -> None:
    from app.domains.creation.models import Episode, ScriptVersion, Shot

    seed_demo_workspace(db_session)
    db_session.commit()
    snapshot = (
        _count(db_session, Episode),
        _count(db_session, ScriptVersion),
        _count(db_session, Shot),
    )

    seed_demo_workspace(db_session)
    db_session.commit()

    assert (
        _count(db_session, Episode),
        _count(db_session, ScriptVersion),
        _count(db_session, Shot),
    ) == snapshot


def test_seeded_accounts_belong_to_the_organization_with_roles(db_session) -> None:
    from app.domains.roles import service as roles_service

    seed_demo_workspace(db_session)
    db_session.commit()

    for index, (email, full_name, _password, role_code, department_name) in enumerate(DEMO_USERS):
        user = db_session.scalar(select(User).where(User.email == email))
        assert user is not None and user.full_name == full_name
        membership = db_session.scalar(
            select(OrganizationMember).where(OrganizationMember.user_id == user.id)
        )
        assert membership is not None and membership.is_active is True
        if department_name:
            department = db_session.get(Department, membership.department_id)
            assert department is not None and department.name == department_name
        assert role_code in roles_service.user_role_codes(
            db_session, user_id=user.id, organization_id=membership.organization_id
        )
        if index == 1:
            member = db_session.scalar(
                select(ProjectMember).where(ProjectMember.user_id == user.id)
            )
            assert member is not None and member.project_role == "owner"


def test_seed_demo_workspace_is_idempotent(db_session) -> None:
    first = seed_demo_workspace(db_session)
    db_session.commit()
    snapshot = (
        _count(db_session, Organization),
        _count(db_session, Department),
        _count(db_session, User),
        _count(db_session, Project),
        _count(db_session, ModelProviderConfig),
    )

    second = seed_demo_workspace(db_session)
    db_session.commit()

    assert second == first
    assert (
        _count(db_session, Organization),
        _count(db_session, Department),
        _count(db_session, User),
        _count(db_session, Project),
        _count(db_session, ModelProviderConfig),
    ) == snapshot
    provider = db_session.scalar(
        select(ModelProviderConfig).where(ModelProviderConfig.code == DEMO_PROVIDER["code"])
    )
    assert provider is not None and provider.capabilities == DEMO_PROVIDER["capabilities"]
