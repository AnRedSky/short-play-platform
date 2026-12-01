"""一键初始化一套可登录、可开工的真实环境。

迁移到 head 之后执行本模块即可得到：组织、部门、账号与角色、模型供应商、
一个示例项目，以及够页面直接看的分集、剧本、人物、分镜与镜头。所有查询都
先按业务键查找再创建，重复执行只补齐缺失数据，不会产生重复组织、重复账号
或重复项目。

    uv run python scripts/seed_db.py --demo

真实环境里这些数据本来就该存在；脚本只是把"从空库到能用"这段路自动化，
不参与任何业务逻辑，也不写入演示专用的表或字段。生产首次初始化只走
``POST /auth/bootstrap``，不使用本模块。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.creation import repository as creation_repo
from app.domains.creation import service as creation_service
from app.domains.creation.models import Character, Script, Storyboard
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
    ("ops@example.com", "示例平台运维", "Ops#2026", "ops", "后期制作部"),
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

# 分集：标题按集号生成，头四集给具体名字，让工作台与分集规划页看起来像真项目。
DEMO_EPISODE_TITLES = {
    1: "雨夜来信",
    2: "对不上的门牌",
    3: "旧案卷宗",
    4: "公开对峙",
}
DEMO_EPISODE_COUNT = int(DEMO_PROJECT["brief"]["episodes"])

DEMO_STORY = {
    "title": "雾城来信",
    "logline": "一个替陌生人写信的女孩，收到一封写给自己的旧信。",
    "synopsis": "雾城连下七天雨。林晚在邮局替人代笔，却收到一封写给自己的旧信；"
    "她顺着信里的地址找到周屿，发现母亲的失踪与这座城的一桩旧案有关。",
}
DEMO_STORY_BIBLE = {
    "世界观": "近未来的南方小城，常年多雨，邮局仍是重要的情感枢纽。",
    "主线": "一封旧信牵出旧案，两个不愿承认过去的人被迫一起追查。",
    "关键事件": ["第 1 集：雨夜错认", "第 6 集：信件与旧案对上", "第 12 集：公开对峙"],
    "结局": "真相公开，母亲的下落有了交代，两人各自和解。",
}
DEMO_CHARACTERS = (
    {
        "name": "林晚",
        "role": "主角",
        "age": "26",
        "appearance": "短髮、深色风衣、随身带一支旧钢笔",
        "costume": "灰蓝风衣 + 米色围巾",
        "goal": "查清母亲失踪的真相",
        "description": "邮局代笔人，习惯替别人说话，不擅长替自己开口。",
        "status": "已确认",
    },
    {
        "name": "周屿",
        "role": "主角",
        "age": "29",
        "appearance": "寸头、旧皮夹克、左手有旧疤",
        "costume": "深棕皮夹克",
        "goal": "把旧案翻出来，也把当年的错认说清",
        "description": "旧案当事人的儿子，习惯用沉默挡问题。",
        "status": "已确认",
    },
)
DEMO_SCRIPT_SCENES = (
    ("内景 邮局 夜", "雨夜", "林晚在柜台后整理代笔信件，一封没有寄件人的信落在她手边。"),
    ("外景 旧公寓 日", "白天", "林晚按地址找到旧公寓，门牌号与信上对不上。"),
)
DEMO_SCRIPT_DIALOGUES = (
    (1, "林晚", "这封信不是我写的。"),
    (2, "周屿", "可它写的是你的名字。"),
)
DEMO_SHOTS = (
    ("wide", "雨夜邮局外景，霓虹在积水里散开", 6, "平视", "固定"),
    ("medium", "林晚在柜台后抬头，信纸占前景", 5, "平视", "轻微推近"),
    ("close", "信封特写，寄件人一栏空白", 3, "俯视", "固定"),
    ("medium", "周屿推门进来，雨水顺着衣角滴下", 5, "仰视", "跟随"),
    ("close", "两人对视，谁都没先开口", 4, "平视", "固定"),
    ("wide", "旧公寓楼道，门牌号特写", 5, "平视", "横移"),
    ("medium", "林晚敲门，门内没有回应", 4, "平视", "固定"),
    ("close", "旧信在手里被攥皱", 3, "俯视", "轻微手持"),
)


@dataclass(frozen=True, slots=True)
class SeedResult:
    organization_id: UUID
    departments: int
    users: int
    roles: int
    project_id: UUID | None
    providers: int
    episodes: int = 0
    shots: int = 0

    def as_dict(self) -> dict[str, str | int | None]:
        return {
            "organization_id": str(self.organization_id),
            "departments": self.departments,
            "users": self.users,
            "roles": self.roles,
            "project_id": str(self.project_id) if self.project_id else None,
            "providers": self.providers,
            "episodes": self.episodes,
            "shots": self.shots,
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


def _ensure_episodes(db: Session, project_id: UUID) -> dict[int, UUID]:
    """按集号补齐 16 集：已存在的不动，标题按固定表给具体名字。"""
    ids: dict[int, UUID] = {}
    for number in range(1, DEMO_EPISODE_COUNT + 1):
        title = DEMO_EPISODE_TITLES.get(number, f"第 {number} 集")
        if creation_repo.episode_number_exists(db, project_id, number):
            episode = db.scalar(
                select(creation_repo.Episode).where(
                    creation_repo.Episode.project_id == project_id,
                    creation_repo.Episode.episode_number == number,
                )
            )
        else:
            episode = creation_service.create_episode(
                db,
                project_id=project_id,
                episode_number=number,
                title=title,
                synopsis=f"{DEMO_STORY['title']} · 第 {number} 集：{title}",
            )
        ids[number] = episode.id
    return ids


def _ensure_story(db: Session, project_id: UUID, actor_user_id: UUID) -> None:
    existing = db.scalar(
        select(creation_repo.Story).where(creation_repo.Story.project_id == project_id)
    )
    if existing is None:
        creation_service.create_story(
            db,
            project_id=project_id,
            title=DEMO_STORY["title"],
            logline=DEMO_STORY["logline"],
            synopsis=DEMO_STORY["synopsis"],
        )
    if not creation_service.list_story_bibles(db, project_id):
        creation_service.create_story_bible(
            db, project_id=project_id, content=DEMO_STORY_BIBLE, created_by=actor_user_id
        )


def _ensure_characters(db: Session, project_id: UUID) -> None:
    for spec in DEMO_CHARACTERS:
        existing = db.scalar(
            select(Character).where(
                Character.project_id == project_id, Character.name == spec["name"]
            )
        )
        if existing is not None:
            continue
        character = Character(project_id=project_id, **spec)
        db.add(character)
    db.flush()


def _ensure_script(db: Session, episode_id: UUID, actor_user_id: UUID) -> None:
    """第一集给一份带场次与对白的剧本，后几集只留空白剧本壳。"""
    script = db.scalar(select(Script).where(Script.episode_id == episode_id))
    if script is None:
        script = creation_service.create_script(
            db, episode_id=episode_id, title=f"{DEMO_STORY['title']} · 第一集 雨夜来信"
        )
    version = creation_service.latest_script_version(db, script.id)
    if version is None:
        version = creation_service.create_script_version(
            db,
            script_id=script.id,
            content="\n".join(
                [
                    "第1集 雨夜来信",
                    "内景 邮局 夜",
                    "林晚：这封信不是我写的。",
                    "周屿：可它写的是你的名字。",
                    "外景 旧公寓 日",
                    "林晚：门牌号对不上。",
                    "周屿：对不上才是线索。",
                ]
            ),
            created_by=actor_user_id,
        )
    for number, (location, time_of_day, summary) in enumerate(DEMO_SCRIPT_SCENES, start=1):
        if creation_repo.script_scene_number_exists(db, version.id, number):
            scene = db.scalar(
                select(creation_repo.ScriptScene).where(
                    creation_repo.ScriptScene.script_version_id == version.id,
                    creation_repo.ScriptScene.scene_number == number,
                )
            )
        else:
            scene = creation_service.create_script_scene(
                db,
                version_id=version.id,
                scene_number=number,
                location=location,
                time_of_day=time_of_day,
                summary=summary,
            )
        if number != 1:
            continue
        for order, name, line in DEMO_SCRIPT_DIALOGUES:
            if creation_repo.dialogue_order_exists(db, scene.id, order):
                continue
            creation_service.create_dialogue(
                db, scene_id=scene.id, order_number=order, character_name=name, content=line
            )


def _ensure_storyboard(db: Session, episode_id: UUID, actor_user_id: UUID) -> UUID:
    """一版分镜 + 8 条镜头 + 镜头契约，固化后即"计划已确认"。"""
    storyboard = db.scalar(
        select(Storyboard).where(Storyboard.episode_id == episode_id).order_by(
            Storyboard.version_number.desc()
        )
    )
    if storyboard is None:
        storyboard = creation_service.create_storyboard(db, episode_id=episode_id, version_number=1)
    shot_ids: list[UUID] = []
    for number, (size, description, duration, angle, move) in enumerate(DEMO_SHOTS, start=1):
        if creation_repo.shot_number_exists(db, storyboard.id, number):
            shot = db.scalar(
                select(creation_repo.Shot).where(
                    creation_repo.Shot.storyboard_id == storyboard.id,
                    creation_repo.Shot.shot_number == number,
                )
            )
        else:
            shot = creation_service.create_shot(
                db,
                storyboard_id=storyboard.id,
                shot_number=number,
                shot_size=size,
                description=description,
                duration_seconds=duration,
                camera_angle=angle,
                camera_move=move,
                prompt=f"{DEMO_PROJECT['title']} · 第 1 集 · 镜头 {number}：{description}",
            )
        shot_ids.append(shot.id)
    contracted = creation_repo.shot_ids_with_contracts(db, shot_ids)
    for shot_id in shot_ids:
        if shot_id in contracted:
            continue
        creation_service.create_shot_contract(
            db, shot_id=shot_id, payload={"source": "seed"}, created_by=actor_user_id
        )
    if storyboard.locked_at is None:
        creation_service.freeze_storyboard(
            db, storyboard_id=storyboard.id, actor_user_id=actor_user_id
        )
    return storyboard.id


def _ensure_project_stage(db: Session, project, actor_user_id: UUID) -> None:
    """把示例项目推进到「生产中」：每一步都走真实状态机，留下可查的流转台账。"""
    from app.domains.projects import service as projects_service
    from app.domains.projects.state_machine import normalize_status
    from app.domains.roles.constants import ALL_PERMISSIONS

    steps = (
        ("start", "示例环境：启动创意策划"),
        ("confirmBrief", "示例环境：确认创意方案"),
        ("submitScript", "示例环境：提交剧本审核"),
        ("approveScript", "示例环境：审核通过并锁定"),
        ("confirmPlan", "示例环境：镜头计划已固化"),
    )
    for action, reason in steps:
        if normalize_status(project.status) == "生产中":
            return
        projects_service.transition_project(
            db,
            project,
            action=action,
            reason=reason,
            expected_state=None,
            permissions=ALL_PERMISSIONS,
            actor_user_id=actor_user_id,
        )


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
    admin_user_id = user_ids[0]
    project_id = _ensure_project(db, organization_id, owner_user_id)
    _ensure_provider(db, organization_id)

    episodes = _ensure_episodes(db, project_id)
    _ensure_story(db, project_id, admin_user_id)
    _ensure_characters(db, project_id)
    _ensure_script(db, episodes[1], admin_user_id)
    _ensure_storyboard(db, episodes[1], admin_user_id)
    project = projects_repo.get_project(db, project_id)
    _ensure_project_stage(db, project, admin_user_id)
    db.flush()

    return SeedResult(
        organization_id=organization_id,
        departments=len(departments),
        users=len(user_ids),
        roles=len(roles_service.ROLE_TEMPLATES),
        project_id=project_id,
        providers=1,
        episodes=len(episodes),
        shots=len(DEMO_SHOTS),
    )
