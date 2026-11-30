"""一键初始化一套可登录、可开工的真实环境。

迁移到 head 之后执行本模块即可得到：组织、部门、账号与角色、模型供应商与
一个示例项目。所有查询都先按业务键查找再创建，重复执行只补齐缺失数据，
不会产生重复组织、重复账号或重复项目。

    uv run python scripts/seed_db.py --demo

真实环境里这些数据本来就该存在；脚本只是把"从空库到能用"这段路自动化，
不参与任何业务逻辑，也不写入演示专用的表或字段。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.models.models import ModelProviderConfig
from app.domains.organizations import repository as organizations_repo
from app.domains.projects import repository as projects_repo
from app.domains.roles import repository as roles_repo
from app.domains.roles import service as roles_service
from app.domains.users import repository as users_repo
from app.utils.crypto import hash_password

DEMO_ORGANIZATION = {"name": "星幕影业（示例）", "slug": "star-screen"}
DEMO_DEPARTMENTS = ("内容制作部", "后期制作部")
DEMO_USERS = (
    # email, 姓名, 初始口令, 角色模板编码, 所在部门
    ("admin@example.com", "示例企业管理员", "Admin#2026", "admin", None),
    ("owner@example.com", "示例项目负责人", "Owner#2026", "owner", "内容制作部"),
    ("staff@example.com", "示例剪辑师", "Staff#2026", "staff", "后期制作部"),
)
DEMO_PROJECT = {
    "code": "SP-10001",
    "title": "示例短剧 · 十六集",
    "summary": "用于验证真实后端闭环的示例项目：分集、剧本、镜头与交付都从这里开始。",
    "brief": {
        "genre": "都市情感",
        "audience": "18-35 岁女性",
        "episodes": 16,
        "duration": "90 秒 / 集",
        "ratio": "9:16",
        "language": "中文",
        "style": "写实、暖色、手持近景",
        "constraints": "不出现真实品牌与真人肖像",
        "budget": 12000,
    },
}
DEMO_PROVIDER = {
    "code": "demo-gateway",
    "name": "自建网关（示例）",
    "adapter": "openai_compatible",
    "base_url": "http://127.0.0.1:8080/v1",
    "capabilities": ["text_generation", "reasoning"],
    "region": "境内",
    "owner_mode": "企业托管",
    "quota_note": "本地自建，按需扩容",
}


@dataclass(frozen=True, slots=True)
class SeedResult:
    organization_id: UUID
    departments: int
    users: int
    roles: int
    project_id: UUID | None
    providers: int

    def as_dict(self) -> dict[str, str | int | None]:
        return {
            "organization_id": str(self.organization_id),
            "departments": self.departments,
            "users": self.users,
            "roles": self.roles,
            "project_id": str(self.project_id) if self.project_id else None,
            "providers": self.providers,
        }


def _ensure_organization(db: Session) -> UUID:
    organization = db.scalar(
        select(organizations_repo.Organization).where(
            organizations_repo.Organization.slug == DEMO_ORGANIZATION["slug"]
        )
    )
    if organization is None:
        organization = organizations_repo.create_organization(
            db, name=DEMO_ORGANIZATION["name"], slug=DEMO_ORGANIZATION["slug"]
        )
    return organization.id


def _ensure_departments(db: Session, organization_id: UUID) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}
    for name in DEMO_DEPARTMENTS:
        department = organizations_repo.find_department_by_name(db, organization_id, name)
        if department is None:
            department = organizations_repo.create_department_row(
                db, organization_id=organization_id, name=name, parent_id=None
            )
        ids[name] = department.id
    return ids


def _ensure_user(
    db: Session,
    *,
    organization_id: UUID,
    email: str,
    full_name: str,
    password: str,
    role_code: str,
    department_name: str | None,
    departments: dict[str, UUID],
) -> UUID:
    user = users_repo.get_user_by_email(db, email)
    if user is None:
        user = users_repo.create_user_row(
            db, email=email, full_name=full_name, password_hash=hash_password(password)
        )
    if not organizations_repo.is_active_member(db, organization_id, user.id):
        organizations_repo.add_member(
            db,
            organization_id=organization_id,
            user_id=user.id,
            department_id=departments.get(department_name or ""),
        )

    role = roles_repo.get_role_by_code(db, organization_id, role_code)
    if role is None:
        role = roles_service.provision_role_template(db, organization_id, role_code)
    roles_service.assign_role(db, user_id=user.id, role_id=role.id)
    return user.id


def _ensure_project(db: Session, organization_id: UUID, owner_user_id: UUID) -> UUID:
    project = projects_repo.get_project_by_code(db, organization_id, DEMO_PROJECT["code"])
    if project is None:
        project = projects_repo.create_project_row(
            db,
            organization_id=organization_id,
            code=DEMO_PROJECT["code"],
            title=DEMO_PROJECT["title"],
            summary=DEMO_PROJECT["summary"],
            owner_user_id=owner_user_id,
            brief=DEMO_PROJECT["brief"],
        )
    if projects_repo.member_role(db, project.id, owner_user_id) is None:
        projects_repo.add_member_row(
            db,
            project_id=project.id,
            user_id=owner_user_id,
            project_role="owner",
            granted_by=owner_user_id,
        )
    return project.id


def _ensure_provider(db: Session, organization_id: UUID) -> None:
    provider = db.scalar(
        select(ModelProviderConfig).where(
            ModelProviderConfig.organization_id == organization_id,
            ModelProviderConfig.code == DEMO_PROVIDER["code"],
        )
    )
    if provider is not None:
        return
    db.add(
        ModelProviderConfig(
            organization_id=organization_id,
            code=DEMO_PROVIDER["code"],
            name=DEMO_PROVIDER["name"],
            adapter=DEMO_PROVIDER["adapter"],
            base_url=DEMO_PROVIDER["base_url"],
            capabilities=list(DEMO_PROVIDER["capabilities"]),
            region=DEMO_PROVIDER["region"],
            owner_mode=DEMO_PROVIDER["owner_mode"],
            quota_note=DEMO_PROVIDER["quota_note"],
        )
    )
    db.flush()


def seed_demo_workspace(db: Session) -> SeedResult:
    """把空库补成可登录、可立项、可配模型的真实环境（幂等）。"""
    roles_service.sync_permission_catalog(db)
    organization_id = _ensure_organization(db)
    departments = _ensure_departments(db, organization_id)

    user_ids: list[UUID] = []
    for email, full_name, password, role_code, department_name in DEMO_USERS:
        user_ids.append(
            _ensure_user(
                db,
                organization_id=organization_id,
                email=email,
                full_name=full_name,
                password=password,
                role_code=role_code,
                department_name=department_name,
                departments=departments,
            )
        )

    owner_user_id = user_ids[1]
    project_id = _ensure_project(db, organization_id, owner_user_id)
    _ensure_provider(db, organization_id)

    return SeedResult(
        organization_id=organization_id,
        departments=len(departments),
        users=len(user_ids),
        roles=len(roles_service.ROLE_TEMPLATES),
        project_id=project_id,
        providers=1,
    )
