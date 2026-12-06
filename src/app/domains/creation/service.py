"""Creation business rules: episodes, story, script, production assets, shots."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.logging import get_logger
from app.domains.creation import repository as creation_repo
from app.domains.creation.models import (
    Character,
    CharacterVersion,
    CreativeBrief,
    CreativePlan,
    Episode,
    ProductionScene,
    Prop,
    PropVersion,
    SceneVersion,
    Script,
    ScriptBlock,
    ScriptDialogue,
    ScriptReview,
    ScriptScene,
    ScriptVersion,
    Shot,
    ShotContract,
    Story,
    StoryBible,
    Storyboard,
    StoryboardUnfreezeRequest,
)
from app.domains.creation.pending import collect_pending_items
from app.domains.creation.script_body import render_blocks_text
from app.domains.projects import service as projects_service
from app.domains.projects.models import Project
from app.domains.projects.state_machine import normalize_status
from app.public.constants import ErrorCode
from app.public.exceptions import (
    AppError,
    ConflictError,
    ValidationError,
    conflict,
    not_found,
    permission_denied,
    validation_error,
)
from app.utils.datetime import format_display

# kind -> (row model, version model, version owner column, "not found" label)
_ASSET_SPEC: dict[str, tuple[type, type, Any, str]] = {
    "character": (Character, CharacterVersion, CharacterVersion.character_id, "Character"),
    "scene": (ProductionScene, SceneVersion, SceneVersion.scene_id, "Scene"),
    "prop": (Prop, PropVersion, PropVersion.prop_id, "Prop"),
}

_ASSET_VERSION_LISTERS = {
    "character": creation_repo.list_character_versions,
    "scene": creation_repo.list_scene_versions,
    "prop": creation_repo.list_prop_versions,
}


def next_version_number(db: Session, model: type, owner_column, owner_id: UUID) -> int:
    return creation_repo.next_version_number(db, model, owner_column, owner_id)


def get_episode_or_404(db: Session, episode_id: UUID) -> Episode:
    episode = creation_repo.get_episode(db, episode_id)
    if episode is None:
        raise not_found("Episode not found")
    return episode


def get_script_or_404(db: Session, script_id: UUID) -> Script:
    script = creation_repo.get_script(db, script_id)
    if script is None:
        raise not_found("Script not found")
    return script


def get_script_version_or_404(db: Session, version_id: UUID) -> ScriptVersion:
    version = creation_repo.get_script_version(db, version_id)
    if version is None:
        raise not_found("Script version not found")
    return version


def get_script_scene_or_404(db: Session, scene_id: UUID) -> ScriptScene:
    scene = creation_repo.get_script_scene(db, scene_id)
    if scene is None:
        raise not_found("Script scene not found")
    return scene


def get_storyboard_or_404(db: Session, storyboard_id: UUID) -> Storyboard:
    storyboard = creation_repo.get_storyboard(db, storyboard_id)
    if storyboard is None:
        raise not_found("Storyboard not found")
    return storyboard


def get_shot_or_404(db: Session, shot_id: UUID) -> Shot:
    shot = creation_repo.get_shot(db, shot_id)
    if shot is None:
        raise not_found("Shot not found")
    return shot


def get_shot_contract_or_404(db: Session, contract_id: UUID) -> ShotContract:
    contract = creation_repo.get_shot_contract(db, contract_id)
    if contract is None:
        raise not_found("Shot contract not found")
    return contract


def _asset_spec(kind: str) -> tuple[type, type, Any, str]:
    spec = _ASSET_SPEC.get(kind)
    if spec is None:
        raise not_found(f"Unknown production asset kind '{kind}'")
    return spec


def get_asset_or_404(db: Session, kind: str, asset_id: UUID) -> Any:
    model, _, _, label = _asset_spec(kind)
    row = db.get(model, asset_id)
    if row is None:
        raise not_found(f"{label} not found")
    return row


def get_character_or_404(db: Session, character_id: UUID) -> Character:
    return get_asset_or_404(db, "character", character_id)


def create_character(db: Session, *, project_id: UUID, payload: Any) -> Character:
    """角色创建：同一项目下人物重名直接拒绝，档案字段逐项落库。"""
    if creation_repo.project_asset_name_exists(db, Character, project_id, payload.name):
        raise conflict("同一项目下已有人物同名", {"name": payload.name})
    row = Character(
        project_id=project_id,
        name=payload.name,
        description=payload.description,
        role=payload.role,
        age=payload.age,
        appearance=payload.appearance,
        costume=payload.costume,
        goal=payload.goal,
        status=payload.status,
    )
    return creation_repo.add_row(db, row)


def delete_character(db: Session, character: Character) -> None:
    """删除人物档案：版本随外键级联删除，场次与台词按姓名引用，不回写。"""
    db.delete(character)
    db.flush()


def serialize_character(db: Session, character: Character) -> dict:
    versions = creation_repo.list_character_versions(db, character.id)
    return {
        "id": str(character.id),
        "project_id": str(character.project_id),
        "name": character.name,
        "role": character.role,
        "age": character.age,
        "appearance": character.appearance,
        "costume": character.costume,
        "goal": character.goal,
        "description": character.description,
        "status": character.status,
        "version_count": len(versions),
    }


def get_scene_asset_or_404(db: Session, scene_id: UUID) -> ProductionScene:
    return get_asset_or_404(db, "scene", scene_id)


def get_prop_or_404(db: Session, prop_id: UUID) -> Prop:
    return get_asset_or_404(db, "prop", prop_id)


def project_of_episode(db: Session, episode_id: UUID) -> UUID:
    return get_episode_or_404(db, episode_id).project_id


def update_episode(db: Session, episode: Episode, changes: dict) -> Episode:
    """改片名与简介：只动传进来的字段，集号与状态不在这一层改。"""
    if "title" in changes:
        title = str(changes["title"] or "").strip()
        if not title:
            raise validation_error("分集标题不能为空", {"title": changes["title"]})
        episode.title = title
    if "synopsis" in changes:
        episode.synopsis = str(changes["synopsis"] or "")
    db.flush()
    return episode


def episode_brief(db: Session, episode: Episode) -> dict:
    """分集编辑读回：片名、简介与数量级信息，供界面改完就地刷新。"""
    return {
        "id": str(episode.id),
        "project_id": str(episode.project_id),
        "episode_number": episode.episode_number,
        "title": episode.title,
        "synopsis": episode.synopsis,
        "status": episode.status,
    }


def project_of_script(db: Session, script_id: UUID) -> UUID:
    return project_of_episode(db, get_script_or_404(db, script_id).episode_id)


def project_of_script_version(db: Session, version_id: UUID) -> UUID:
    return project_of_script(db, get_script_version_or_404(db, version_id).script_id)


def project_of_script_scene(db: Session, scene_id: UUID) -> UUID:
    return project_of_script_version(db, get_script_scene_or_404(db, scene_id).script_version_id)


def project_of_storyboard(db: Session, storyboard_id: UUID) -> UUID:
    return project_of_episode(db, get_storyboard_or_404(db, storyboard_id).episode_id)


def project_of_shot(db: Session, shot_id: UUID) -> UUID:
    return project_of_storyboard(db, get_shot_or_404(db, shot_id).storyboard_id)


def project_of_shot_contract(db: Session, contract_id: UUID) -> UUID:
    return project_of_shot(db, get_shot_contract_or_404(db, contract_id).shot_id)


SHOT_DIFF_FIELDS = (
    ("shot_size", "景别"),
    ("description", "画面"),
    ("duration_seconds", "时长"),
    ("camera_angle", "机位"),
    ("camera_move", "运镜"),
    ("prompt", "提示词"),
)


def diff_storyboard_versions(db: Session, *, storyboard_id: UUID, base_id: UUID) -> dict:
    """对比同一集两个计划版本：镜头与契约的增删改，供页面核对升级改动。"""
    current = get_storyboard_or_404(db, storyboard_id)
    base = get_storyboard_or_404(db, base_id)
    if current.episode_id != base.episode_id:
        raise ValidationError(
            "Both plan versions must belong to the same episode",
            code="plan_version_mismatch",
        )
    current_shots = {shot.shot_number: shot for shot in creation_repo.list_shots(db, current.id)}
    base_shots = {shot.shot_number: shot for shot in creation_repo.list_shots(db, base.id)}

    added = sorted(set(current_shots) - set(base_shots))
    removed = sorted(set(base_shots) - set(current_shots))
    changed: list[dict] = []
    for number in sorted(set(current_shots) & set(base_shots)):
        fields = [
            label
            for field, label in SHOT_DIFF_FIELDS
            if getattr(current_shots[number], field) != getattr(base_shots[number], field)
        ]
        if fields:
            changed.append({"shot": number, "fields": fields})

    current_contracts = creation_repo.latest_contracts_by_shot(
        db, [shot.id for shot in current_shots.values()]
    )
    base_contracts = creation_repo.latest_contracts_by_shot(
        db, [shot.id for shot in base_shots.values()]
    )
    by_number_base = {number: base_contracts.get(shot.id) for number, shot in base_shots.items()}
    contract_added = 0
    contract_changed = 0
    contract_removed = 0
    contract_missing: list[int] = []
    for number, shot in current_shots.items():
        now = current_contracts.get(shot.id)
        before = by_number_base.get(number)
        if now is None:
            contract_missing.append(number)
        elif before is None:
            contract_added += 1
        elif dict(now.payload) != dict(before.payload):
            contract_changed += 1
    for number, before in by_number_base.items():
        if before is not None and number not in current_shots:
            contract_removed += 1

    missing_tail = (
        f"（缺号 {('、'.join(str(n) for n in contract_missing[:8]))}）"
        if contract_missing
        else ""
    )
    return {
        "id": str(current.id),
        "record_id": str(current.id),
        "base_id": str(base.id),
        "version": f"v{current.version_number}",
        "base_version": f"v{base.version_number}",
        "shots": {
            "added": added,
            "removed": removed,
            "changed": changed,
            "unchanged": len(set(current_shots) & set(base_shots)) - len(changed),
        },
        "contracts": {
            "added": contract_added,
            "changed": contract_changed,
            "removed": contract_removed,
            "missing": contract_missing,
        },
        "summary": (
            f"镜头 +{len(added)} −{len(removed)} 改{len(changed)}；"
            f"契约 +{contract_added} 改{contract_changed} 缺{len(contract_missing)}"
            f"{missing_tail}"
        ),
    }


def assert_shot_dispatchable(db: Session, shot_id: UUID) -> Storyboard:
    """派发准入：镜头所属计划版本必须已固化，避免绕过计划直接投产。"""
    shot = get_shot_or_404(db, shot_id)
    storyboard = get_storyboard_or_404(db, shot.storyboard_id)
    if storyboard.locked_at is None:
        raise ConflictError(
            "Plan version must be frozen before dispatching shots",
            code="plan_not_frozen",
            details={"storyboard": str(storyboard.id)},
        )
    return storyboard


def ensure_unique_episode_number(db: Session, project_id: UUID, episode_number: int) -> None:
    if creation_repo.episode_number_exists(db, project_id, episode_number):
        raise conflict(
            "Episode number already exists in this project", {"episode_number": episode_number}
        )


def ensure_episode(db: Session, *, project_id: UUID, episode_number: int) -> Episode:
    """剪辑先开工、分集还没建时补建这一集。

    时间线是针对「第几集」建的，能在剪辑那边立起来就说明这一集已经开始制作；
    分集清单只认分集表，不补这一行的话会出现「交付包说分集视频已就绪、分集页说还没建集」。
    已存在就直接返回，不覆盖片名、简介与状态。
    """
    existing = db.scalars(
        select(Episode).where(
            Episode.project_id == project_id, Episode.episode_number == episode_number
        )
    ).first()
    if existing is not None:
        return existing
    return create_episode(
        db, project_id=project_id, episode_number=episode_number, title=f"第 {episode_number} 集"
    )


def ensure_unique_shot_number(db: Session, storyboard_id: UUID, shot_number: int) -> None:
    if creation_repo.shot_number_exists(db, storyboard_id, shot_number):
        raise conflict(
            "Shot number already exists in this storyboard", {"shot_number": shot_number}
        )


# --- reads --------------------------------------------------------------------


def list_episodes(
    db: Session, project_id: UUID, *, offset: int = 0, limit: int | None = None
) -> list[Episode]:
    return creation_repo.list_episodes(db, project_id, offset=offset, limit=limit)


def episode_content_counts(db: Session, project_id: UUID) -> dict[int, dict[str, int | None]]:
    """分集清单要显示的「几场」「几镜」：场次按最新剧本版本、镜头按最新分镜版本。

    旧版本不计入，避免一改稿场次就翻倍；没有剧本或分镜的集留空，不拿零充数。
    """
    episodes = creation_repo.list_episodes(db, project_id)
    if not episodes:
        return {}
    numbers = {row.id: row.episode_number for row in episodes}

    def latest_counts(rows: list[tuple[UUID, int, int]]) -> dict[int, int]:
        best: dict[UUID, tuple[int, int]] = {}
        for owner, version, count in rows:
            if owner not in best or version > best[owner][0]:
                best[owner] = (version, count)
        return {numbers[owner]: count for owner, (_, count) in best.items() if owner in numbers}

    scenes = latest_counts(creation_repo.scene_counts_by_episode(db, project_id))
    shots = latest_counts(creation_repo.shot_counts_by_episode(db, project_id))
    return {
        number: {"scenes": scenes.get(number), "shots": shots.get(number)}
        for number in numbers.values()
    }


def list_stories(db: Session, project_id: UUID) -> list[Story]:
    return creation_repo.list_stories(db, project_id)


def list_story_bibles(db: Session, project_id: UUID) -> list[StoryBible]:
    return creation_repo.list_story_bibles(db, project_id)


def list_script_versions(db: Session, script_id: UUID) -> list[ScriptVersion]:
    return creation_repo.list_script_versions(db, script_id)


def list_script_scenes(db: Session, version_id: UUID) -> list[ScriptScene]:
    return creation_repo.list_script_scenes(db, version_id)


def list_script_reviews(db: Session, script_id: UUID) -> list[ScriptReview]:
    return creation_repo.list_script_reviews(db, script_id)


def list_project_assets(db: Session, kind: str, project_id: UUID) -> list:
    model, _, _, _ = _asset_spec(kind)
    return creation_repo.list_project_assets(db, model, project_id)


def serialize_location(scene: ProductionScene, latest_version: int | None) -> dict:
    """场地页行：编号、内外景、光线色彩、参考图与授权口径。"""
    urls = scene.reference_urls or []
    return {
        "id": scene.code,
        # 卡片上的编号是业务编号，编辑档案要的是内部编号，两个都给出。
        "record_id": str(scene.id),
        "name": scene.name,
        "type": scene.scene_type,
        "layout": scene.layout,
        "light": scene.lighting,
        "color": scene.color_tone,
        "props": scene.props_note,
        "description": scene.description,
        "refs": len(urls),
        "version": f"v{latest_version}" if latest_version else "—",
        "rights": scene.rights_note,
        "status": scene.status,
    }


def list_project_locations(db: Session, project_id: UUID) -> list[dict]:
    scenes = creation_repo.list_project_assets(db, ProductionScene, project_id)
    versions = creation_repo.latest_scene_versions(db, [scene.id for scene in scenes])
    return [serialize_location(scene, versions.get(scene.id)) for scene in scenes]


PROP_KINDS = ("道具", "服装")
PROP_KIND_DEFAULT = "道具"
PROP_VERSION_LABELS = {"draft": "草稿", "approved": "已定稿", "archived": "已归档"}


def serialize_prop(prop: Prop, version: PropVersion | None) -> dict:
    """道具台账行：分类决定进「道具」还是「服装」需求，外观取最新一版。"""
    return {
        "id": str(prop.id),
        "name": prop.name,
        "type": prop.kind or PROP_KIND_DEFAULT,
        "owner": prop.owner,
        "description": prop.description,
        "look": (version.appearance if version else "") or prop.description,
        "state": prop.state,
        # 外观版本的审核状态单独给：它不是剧情里的状态变化。
        "version_status": (
            PROP_VERSION_LABELS.get(version.status, "草稿") if version else "未出外观版本"
        ),
        "refs": 1 if version and version.reference_storage_key else 0,
        "version": f"v{version.version_number}" if version else "—",
    }


def list_project_props(db: Session, project_id: UUID) -> list[dict]:
    """道具与服装共用一张台账：工作台场景道具页与六类需求都读这一份。"""
    props = creation_repo.list_project_assets(db, Prop, project_id)
    versions = creation_repo.latest_prop_versions(db, [prop.id for prop in props])
    return [serialize_prop(prop, versions.get(prop.id)) for prop in props]


STORYBOARD_STATUS_LABELS = {
    "draft": "编排中",
    "approved": "已固化",
    "archived": "已归档",
}


def freeze_storyboard(
    db: Session, *, storyboard_id: UUID, actor_user_id: UUID
) -> Storyboard:
    """固化一次计划版本：镜头契约必须齐备，重复固化拒绝。"""
    storyboard = get_storyboard_or_404(db, storyboard_id)
    if storyboard.locked_at is not None:
        raise ConflictError("Plan version already frozen", code="storyboard_already_locked")
    shots = creation_repo.list_shots(db, storyboard_id)
    if not shots:
        raise ValidationError("Plan has no shots to freeze", code="storyboard_empty")
    contracted = creation_repo.shot_ids_with_contracts(db, [shot.id for shot in shots])
    missing = [shot for shot in shots if shot.id not in contracted]
    if missing:
        raise ValidationError(
            "Every shot needs a contract before freezing",
            code="shot_contract_incomplete",
            details={"missing": len(missing), "total": len(shots)},
        )
    # 契约在场之后再校验齐备度与集内时长：同一份报告既是页面预告也是固化准入。
    from app.domains.creation import readiness

    readiness.assert_ready(db, storyboard)
    storyboard.locked_at = datetime.now(UTC)
    storyboard.locked_by = actor_user_id
    storyboard.status = "approved"
    storyboard.asset_baseline = _asset_baseline_snapshot(db, storyboard)
    return storyboard


def _asset_baseline_snapshot(db: Session, storyboard: Storyboard) -> dict:
    """固化时把当时的资产基线存下来：指纹 + 缺失摘要，不阻断固化。

    关键资产未锁定时固化仍然放行（缺角色也可能先排镜头），但基线必须留痕，
    交付阶段才能说明「这一版计划当时依据的是哪一份资产口径」。
    """
    from app.domains.assets import baseline as asset_baseline

    project_id = project_of_episode(db, storyboard.episode_id)
    report = asset_baseline.build(db, project_id)
    missing = [f"{item['kind_text']}「{item['name']}」" for item in report["missing"]]
    return {
        "fingerprint": report["fingerprint"],
        "ready": report["ready"],
        "missing_count": len(missing),
        "missing": missing[:20],
        "at": datetime.now(UTC).isoformat(),
    }


def backfill_shot_contracts(
    db: Session, *, storyboard_id: UUID, actor_user_id: UUID
) -> dict:
    """给缺契约的镜头补草稿：优先沿用同集上一版同镜头号的最新契约载荷。"""
    storyboard = get_storyboard_or_404(db, storyboard_id)
    if storyboard.locked_at is not None:
        raise ConflictError(
            "A frozen plan version cannot gain new contracts",
            code="plan_already_frozen",
        )
    shots = creation_repo.list_shots(db, storyboard.id)
    existing = creation_repo.shot_ids_with_contracts(db, [shot.id for shot in shots])
    missing = [shot for shot in shots if shot.id not in existing]
    if not missing:
        return {"created": 0, "from_previous": 0, "drafted": 0, "remaining": []}

    previous = creation_repo.previous_storyboard(
        db, storyboard.episode_id, storyboard.version_number
    )
    previous_by_number: dict[int, ShotContract] = {}
    if previous is not None:
        previous_shots = creation_repo.list_shots(db, previous.id)
        previous_contracts = creation_repo.latest_contracts_by_shot(
            db, [shot.id for shot in previous_shots]
        )
        previous_by_number = {
            shot.shot_number: previous_contracts[shot.id]
            for shot in previous_shots
            if shot.id in previous_contracts
        }

    from_previous = 0
    drafted = 0
    for shot in missing:
        borrowed = previous_by_number.get(shot.shot_number)
        if borrowed is not None:
            payload = dict(borrowed.payload)
            from_previous += 1
        else:
            payload = {
                "duration_seconds": shot.duration_seconds,
                "camera_angle": shot.camera_angle,
                "camera_move": shot.camera_move,
            }
            drafted += 1
        db.add(
            ShotContract(
                shot_id=shot.id,
                version_number=1,
                payload=payload,
                status="draft",
                created_by=actor_user_id,
            )
        )
    db.flush()
    covered = creation_repo.shot_ids_with_contracts(db, [shot.id for shot in shots])
    remaining = [shot.shot_number for shot in shots if shot.id not in covered]
    return {
        "created": len(missing),
        "from_previous": from_previous,
        "drafted": drafted,
        "remaining": remaining,
    }


def request_storyboard_unfreeze(
    db: Session, *, storyboard_id: UUID, reason: str, actor_user_id: UUID
) -> StoryboardUnfreezeRequest:
    """解冻申请：已固化版本才能申请，同一版本只允许一条待审批申请。"""
    storyboard = get_storyboard_or_404(db, storyboard_id)
    if storyboard.locked_at is None:
        raise ConflictError(
            "Only a frozen plan version can be unfrozen", code="plan_not_frozen"
        )
    reason = reason.strip()
    if len(reason) < 4:
        raise ValidationError(
            "A reason of at least 4 characters is required", code="unfreeze_reason_required"
        )
    if creation_repo.pending_unfreeze_request(db, storyboard_id) is not None:
        raise ConflictError(
            "An unfreeze request is already pending", code="unfreeze_pending"
        )
    request = StoryboardUnfreezeRequest(
        storyboard_id=storyboard_id,
        reason=reason,
        status="待审批",
        requested_by=actor_user_id,
    )
    db.add(request)
    db.flush()
    return request


def decide_storyboard_unfreeze(
    db: Session,
    *,
    request_id: UUID,
    approve: bool,
    note: str,
    actor_user_id: UUID,
) -> StoryboardUnfreezeRequest:
    """审批解冻：通过后清空固化事件、回到编排中；驳回保留固化。"""
    request = creation_repo.get_unfreeze_request(db, request_id)
    if request is None:
        raise not_found("Unfreeze request not found")
    if request.status != "待审批":
        raise ConflictError("Request is already decided", code="unfreeze_closed")
    storyboard = get_storyboard_or_404(db, request.storyboard_id)
    if storyboard.locked_at is None and approve:
        raise ConflictError(
            "Plan version is no longer frozen", code="plan_not_frozen"
        )
    request.status = "已通过" if approve else "已驳回"
    request.decided_by = actor_user_id
    request.decided_at = datetime.now(UTC)
    request.decision_note = note.strip()
    if approve:
        storyboard.locked_at = None
        storyboard.locked_by = None
        storyboard.status = "draft"
    return request


def project_of_unfreeze_request(db: Session, request_id: UUID) -> UUID:
    request = creation_repo.get_unfreeze_request(db, request_id)
    if request is None:
        raise not_found("Unfreeze request not found")
    return project_of_storyboard(db, request.storyboard_id)


def clone_storyboard_version(
    db: Session, *, storyboard_id: UUID, actor_user_id: UUID
) -> Storyboard:
    """从已固化版本派生下一版：复制镜头与每镜头最新契约，不复制任务。"""
    source = get_storyboard_or_404(db, storyboard_id)
    if source.locked_at is None:
        raise ConflictError(
            "Only a frozen plan version can seed the next version",
            code="plan_not_frozen",
        )
    clone = Storyboard(
        episode_id=source.episode_id,
        version_number=next_version_number(
            db, Storyboard, Storyboard.episode_id, source.episode_id
        ),
        status="draft",
    )
    db.add(clone)
    db.flush()
    shots = creation_repo.list_shots(db, source.id)
    contracts = creation_repo.latest_contracts_by_shot(db, [shot.id for shot in shots])
    for shot in shots:
        copied = Shot(
            storyboard_id=clone.id,
            scene_id=shot.scene_id,
            shot_number=shot.shot_number,
            shot_size=shot.shot_size,
            description=shot.description,
            duration_seconds=shot.duration_seconds,
            camera_angle=shot.camera_angle,
            camera_move=shot.camera_move,
            prompt=shot.prompt,
            status=shot.status,
        )
        db.add(copied)
        db.flush()
        contract = contracts.get(shot.id)
        if contract is not None:
            db.add(
                ShotContract(
                    shot_id=copied.id,
                    version_number=1,
                    payload=dict(contract.payload),
                    status="draft",
                    created_by=actor_user_id,
                )
            )
    return clone


def serialize_storyboard_plan(
    storyboard: Storyboard,
    episode: Episode,
    *,
    shots: int,
    contracted: int,
    missing: list[int],
    tasks: int,
    cost: str = "—",
    unfreeze: str = "—",
    unfreeze_id: str | None = None,
) -> dict:
    """计划行：固化状态以固化事件为准，契约缺口给出具体镜头号。"""
    locked = storyboard.locked_at
    return {
        "id": f"PP-{episode.episode_number}-v{storyboard.version_number}",
        "record_id": str(storyboard.id),
        "version": f"v{storyboard.version_number}",
        "scope": f"第 {episode.episode_number} 集",
        "shots": shots,
        "contracted": contracted,
        "missing": "、".join(str(number) for number in missing[:8]) if missing else "—",
        "tasks": tasks,
        "cost": cost,
        "unfreeze": unfreeze,
        "unfreeze_id": unfreeze_id,
        "frozen": format_display(locked),
        "status": "已固化" if locked else STORYBOARD_STATUS_LABELS.get(
            storyboard.status, storyboard.status
        ),
        "asset_baseline": dict(storyboard.asset_baseline or {}),
    }


def list_project_storyboard_plans(db: Session, project_id: UUID) -> list[dict]:
    rows = creation_repo.list_project_storyboards(db, project_id)
    ids = [storyboard.id for storyboard, _ in rows]
    stats = creation_repo.storyboard_shot_stats(db, ids)
    task_counts = creation_repo.storyboard_task_counts(db, ids)
    costs = creation_repo.storyboard_costs(db, project_id, ids)
    gaps = creation_repo.missing_contract_shot_numbers(db, ids)
    unfreezes = creation_repo.latest_unfreeze_requests(db, ids)
    plans: list[dict] = []
    for storyboard, episode in rows:
        shots, contracted = stats.get(storyboard.id, (0, 0))
        request = unfreezes.get(storyboard.id)
        plans.append(
            serialize_storyboard_plan(
                storyboard,
                episode,
                shots=shots,
                contracted=contracted,
                missing=gaps.get(storyboard.id, []),
                tasks=task_counts.get(storyboard.id, 0),
                cost=f"¥{costs[storyboard.id]:,.2f}" if storyboard.id in costs else "—",
                unfreeze=f"解冻{request.status}" if request is not None else "—",
                unfreeze_id=str(request.id) if request is not None else None,
            )
        )
    return plans


def list_shots(db: Session, storyboard_id: UUID) -> list[Shot]:
    return creation_repo.list_shots(db, storyboard_id)


SHOT_SIZE_LABELS = {
    "extreme_wide": "大远景",
    "wide": "全景",
    "medium": "中景",
    "close_up": "近景",
    "extreme_close_up": "特写",
}


def list_project_shots(
    db: Session,
    *,
    project: Any,
    episode_number: int | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[dict]:
    """项目镜头清单：每集只取最新分镜版本的镜头，供导演与配音页面统一取数。"""
    rows = db.execute(
        select(Shot, Storyboard, Episode)
        .join(Storyboard, Shot.storyboard_id == Storyboard.id)
        .join(Episode, Storyboard.episode_id == Episode.id)
        .where(Episode.project_id == project.id)
        .order_by(Episode.episode_number, Storyboard.version_number, Shot.shot_number)
    ).all()
    latest: dict[UUID, tuple[int, UUID]] = {}
    for _, storyboard, episode in rows:
        current = latest.get(episode.id)
        if current is None or storyboard.version_number > current[0]:
            latest[episode.id] = (storyboard.version_number, storyboard.id)

    out: list[dict] = []
    for shot, storyboard, episode in rows:
        if latest.get(episode.id, (0, None))[1] != storyboard.id:
            continue
        if episode_number is not None and episode.episode_number != episode_number:
            continue
        if status and shot.status != status:
            continue
        out.append(
            {
                "id": f"SH-{project.code}-E{episode.episode_number:02d}-{shot.shot_number:02d}",
                "record_id": str(shot.id),
                "project": project.code,
                "ep": episode.episode_number,
                "episodeTitle": episode.title,
                "storyboard": f"{episode.episode_number:02d} / v{storyboard.version_number}",
                "no": f"SH-{shot.shot_number:02d}",
                "order": shot.shot_number,
                "frame": SHOT_SIZE_LABELS.get(shot.shot_size, shot.shot_size),
                "desc": shot.description,
                "duration": f"{shot.duration_seconds}s" if shot.duration_seconds else "—",
                "angle": shot.camera_angle or "—",
                "move": shot.camera_move or "—",
                "prompt": shot.prompt,
                # 交接需求用这两项：视觉要求与环境声，和质检状态分开。
                "vfx": shot.vfx_note,
                "ambience": shot.ambience_note,
                "status": shot.status,
            }
        )
        if len(out) >= limit:
            break
    return out


def list_shot_contracts(db: Session, shot_id: UUID) -> list[ShotContract]:
    return creation_repo.list_shot_contracts(db, shot_id)


def list_asset_versions(db: Session, kind: str, asset_id: UUID) -> list:
    get_asset_or_404(db, kind, asset_id)
    lister = _ASSET_VERSION_LISTERS[kind]
    return lister(db, asset_id)


# --- writes -------------------------------------------------------------------


def create_episode(
    db: Session, *, project_id: UUID, episode_number: int, title: str, synopsis: str = ""
) -> Episode:
    ensure_unique_episode_number(db, project_id, episode_number)
    episode = Episode(
        project_id=project_id, episode_number=episode_number, title=title, synopsis=synopsis
    )
    return creation_repo.add_row(db, episode)


def create_story(
    db: Session, *, project_id: UUID, title: str, logline: str = "", synopsis: str = ""
) -> Story:
    story = Story(project_id=project_id, title=title, logline=logline, synopsis=synopsis)
    return creation_repo.add_row(db, story)


def create_story_bible(
    db: Session, *, project_id: UUID, content: dict, created_by: UUID | None
) -> StoryBible:
    bible = StoryBible(
        project_id=project_id,
        version_number=next_version_number(db, StoryBible, StoryBible.project_id, project_id),
        content=content,
        created_by=created_by,
    )
    return creation_repo.add_row(db, bible)


def create_script(db: Session, *, episode_id: UUID, title: str) -> Script:
    get_episode_or_404(db, episode_id)
    script = Script(episode_id=episode_id, title=title)
    return creation_repo.add_row(db, script)


def create_script_version(
    db: Session, *, script_id: UUID, content: str, created_by: UUID | None
) -> ScriptVersion:
    get_script_or_404(db, script_id)
    version = ScriptVersion(
        script_id=script_id,
        version_number=next_version_number(db, ScriptVersion, ScriptVersion.script_id, script_id),
        content=content,
        created_by=created_by,
    )
    return creation_repo.add_row(db, version)


def create_script_scene(
    db: Session,
    *,
    version_id: UUID,
    scene_number: int,
    location: str,
    time_of_day: str,
    summary: str,
) -> ScriptScene:
    get_script_version_or_404(db, version_id)
    if creation_repo.script_scene_number_exists(db, version_id, scene_number):
        raise conflict(
            "Scene number already exists in this script version",
            {"scene_number": scene_number},
        )
    scene = ScriptScene(
        script_version_id=version_id,
        scene_number=scene_number,
        location=location,
        time_of_day=time_of_day,
        summary=summary,
    )
    return creation_repo.add_row(db, scene)


def create_dialogue(
    db: Session, *, scene_id: UUID, order_number: int, character_name: str, content: str
) -> ScriptDialogue:
    get_script_scene_or_404(db, scene_id)
    if creation_repo.dialogue_order_exists(db, scene_id, order_number):
        raise conflict(
            "Dialogue order already exists in this scene", {"order_number": order_number}
        )
    dialogue = ScriptDialogue(
        script_scene_id=scene_id,
        order_number=order_number,
        character_name=character_name,
        content=content,
    )
    return creation_repo.add_row(db, dialogue)


def list_script_blocks(db: Session, version_id: UUID) -> list[ScriptBlock]:
    """读一版正文的段落序列，按版本内编号返回，未记录的版本返回空表。"""
    get_script_version_or_404(db, version_id)
    return creation_repo.list_script_blocks(db, version_id)


def _assert_version_editable(db: Session, version: ScriptVersion) -> None:
    """已有评审结论的版本不可再改：通过或退回都要留痕，改动须落到新版本。"""
    review = creation_repo.get_script_review(db, version.id)
    locked = version.status != "draft" or review is not None
    if not locked:
        return
    decision = review.decision if review is not None else version.status
    raise AppError(
        "该剧本版本已有审核结论，正文不可直接改写，请基于当前草案新建版本",
        code=ErrorCode.SCRIPT_VERSION_LOCKED,
        status_code=409,
        details={"script_version_id": str(version.id), "decision": decision},
    )


def _validate_blocks(blocks: list[Any], scenes: dict[UUID, ScriptScene]) -> None:
    """段落入参校验：内容不能空，场次必须属于基准版或最新版之一。"""
    for index, item in enumerate(blocks, start=1):
        if not str(item.content or "").strip():
            raise AppError(
                "段落内容不能为空",
                code=ErrorCode.VALIDATION_ERROR,
                status_code=422,
                details={"block_number": index},
            )
        if item.scene_id is not None and item.scene_id not in scenes:
            raise AppError(
                "段落归属的场次不属于该剧本版本",
                code=ErrorCode.VALIDATION_ERROR,
                status_code=422,
                details={"block_number": index, "scene_id": str(item.scene_id)},
            )


def _persist_blocks(
    db: Session,
    *,
    version: ScriptVersion,
    blocks: list[Any],
    scenes: dict[UUID, ScriptScene],
) -> None:
    """把段落写进指定版本：编号从 1 连续重排，同时刷新版本行上的整篇正文快照。"""
    rows: list[ScriptBlock] = []
    for index, item in enumerate(blocks, start=1):
        row = ScriptBlock(
            script_version_id=version.id,
            script_scene_id=item.scene_id,
            block_number=index,
            block_type=item.block_type,
            speaker=str(item.speaker or "").strip(),
            content=str(item.content or "").strip(),
            note=str(item.note or "").strip(),
        )
        db.add(row)
        rows.append(row)
    db.flush()
    version.content = render_blocks_text(rows, scenes)


def _block_signature(row: Any) -> tuple[str, str, str]:
    """段落比对只看类型、说话人与内容：三处都没动才算「同一段没被改」。"""
    return (
        str(getattr(row, "block_type", "")),
        str(getattr(row, "speaker", "") or "").strip(),
        str(getattr(row, "content", "") or "").strip(),
    )


class _BlockDraft:
    """合并时把最新版段落包成与入参同形的对象，交给同一段落库逻辑。"""

    __slots__ = ("block_type", "content", "note", "scene_id", "speaker")

    def __init__(self, row: ScriptBlock) -> None:
        self.block_type = row.block_type
        self.speaker = row.speaker
        self.content = row.content
        self.note = row.note
        self.scene_id = row.script_scene_id


def _merge_blocks(
    db: Session,
    *,
    base: ScriptVersion,
    latest: ScriptVersion,
    blocks: list[Any],
) -> tuple[list[Any], list[dict]]:
    """三方合并：以最新版为底，只把「相对基准版确实改过」的段替换进来。

    同段被两人改过、同段被他人删掉、客户端携带的段版本已落后，三种情况都算冲突并原样回报，
    由调用方决定提示还是重试；不同段各改各的，互不覆盖。
    """
    base_blocks = {row.block_number: row for row in creation_repo.list_script_blocks(db, base.id)}
    latest_blocks = {
        row.block_number: row for row in creation_repo.list_script_blocks(db, latest.id)
    }
    conflicts: list[dict] = []
    replacements: dict[int, Any] = {}
    appended: list[Any] = []
    for item in blocks:
        number = getattr(item, "base_block_number", None)
        if number is None:
            appended.append(item)
            continue
        base_row = base_blocks.get(number)
        if base_row is None:
            appended.append(item)
            continue
        latest_row = latest_blocks.get(number)
        if latest_row is None:
            conflicts.append(
                {
                    "block_number": number,
                    "reason": "该段已被他人删除",
                }
            )
            continue
        base_signature = _block_signature(base_row)
        if _block_signature(item) == base_signature:
            # 这一段没动过：整段让位给最新版，避免把别人刚改好的内容冲回去。
            continue
        if _block_signature(latest_row) != base_signature:
            conflicts.append({"block_number": number, "reason": "该段已被他人修改"})
            continue
        replacements[number] = item

    merged: list[Any] = []
    for number in sorted(latest_blocks):
        merged.append(replacements.get(number) or _BlockDraft(latest_blocks[number]))
    merged.extend(appended)
    return merged, conflicts


def _stale_block_conflicts(
    db: Session, *, version: ScriptVersion, blocks: list[Any]
) -> list[dict]:
    """客户端带来的段修订号落后于库内时先拦下来，避免拿旧内容覆盖新内容。"""
    rows = {row.block_number: row for row in creation_repo.list_script_blocks(db, version.id)}
    conflicts: list[dict] = []
    for item in blocks:
        number = getattr(item, "base_block_number", None)
        declared = getattr(item, "base_revision", None)
        if number is None or declared is None:
            continue
        row = rows.get(number)
        if row is not None and row.revision > int(declared):
            conflicts.append({"block_number": number, "reason": "该段版本落后，请刷新后重试"})
    return conflicts


def save_script_blocks(
    db: Session,
    *,
    version: ScriptVersion,
    blocks: list[Any],
    actor_user_id: UUID | None,
    base: ScriptVersion | None = None,
    scene_drafts: list[Any] | None = None,
) -> tuple[ScriptVersion, dict]:
    """按段保存正文：基于给定版本生成新版本，旧版本保持不可变。

    若同一份剧本已有更新版本（他人先保存过），按三方合并处理：以最新版为底，只覆盖相对
    基准版真正改过的段落；同段撞改、同段被删、段版本落后都会以冲突回报，不落半成品。
    段落顺序即提交顺序，编号在新版本内从 1 连续重排；空段落直接拒绝。
    带 ``scene_drafts`` 时按场次号把场次骨架一并克隆进新版本，段落据此归场。
    """
    base_version = base or version
    _assert_version_editable(db, base_version)
    latest = creation_repo.latest_script_version(db, base_version.script_id)
    stale = _stale_block_conflicts(db, version=base_version, blocks=blocks)
    if stale:
        raise AppError(
            "正文有段落版本落后，请刷新后重试",
            code=ErrorCode.SCRIPT_BLOCK_CONFLICT,
            status_code=409,
            details={
                "base_version": base_version.version_number,
                "latest_version": (latest or base_version).version_number,
                "blocks": stale,
            },
        )
    merged = False
    if latest is not None and latest.id != base_version.id and blocks:
        blocks, conflicts = _merge_blocks(db, base=base_version, latest=latest, blocks=blocks)
        if conflicts:
            raise AppError(
                "正文有段落被他人改过，请先确认冲突段落",
                code=ErrorCode.SCRIPT_BLOCK_CONFLICT,
                status_code=409,
                details={
                    "base_version": base_version.version_number,
                    "latest_version": latest.version_number,
                    "blocks": conflicts,
                },
            )
        merged = True

    base_scenes = creation_repo.list_script_scenes(db, base_version.id)
    scenes = {scene.id: scene for scene in base_scenes}
    if latest is not None and latest.id != base_version.id:
        scenes.update(
            {scene.id: scene for scene in creation_repo.list_script_scenes(db, latest.id)}
        )
    _validate_blocks(blocks, scenes)

    new_version = ScriptVersion(
        script_id=base_version.script_id,
        version_number=next_version_number(
            db, ScriptVersion, ScriptVersion.script_id, base_version.script_id
        ),
        content="",
        created_by=actor_user_id,
    )
    creation_repo.add_row(db, new_version)
    cloned: dict[int, ScriptScene] = {}
    if scene_drafts:
        cloned = _clone_scene_drafts(db, version=new_version, drafts=scene_drafts)
        _bind_scenes(blocks, cloned=cloned, scenes=scenes)
    render_scenes = {**scenes, **{row.id: row for row in cloned.values()}}
    _persist_blocks(db, version=new_version, blocks=blocks, scenes=render_scenes)
    return new_version, {
        "merged": merged,
        "basedOn": base_version.version_number,
        "latestVersion": (latest or base_version).version_number,
        "blocks": len(blocks),
    }


def _clone_scene_drafts(
    db: Session, *, version: ScriptVersion, drafts: list[Any]
) -> dict[int, ScriptScene]:
    """把提交的场次骨架克隆进新版本，场次号在集内唯一，重复直接拒绝。"""
    cloned: dict[int, ScriptScene] = {}
    for draft in drafts:
        number = int(draft.scene_number)
        if number in cloned:
            raise ValidationError("场次号重复", details={"scene_number": number})
        row = ScriptScene(
            script_version_id=version.id,
            scene_number=number,
            location=str(getattr(draft, "location", "") or "").strip(),
            time_of_day=str(getattr(draft, "time_of_day", "") or "").strip(),
            summary=str(getattr(draft, "summary", "") or "").strip(),
        )
        db.add(row)
        cloned[number] = row
    db.flush()
    return cloned


def _bind_scenes(
    blocks: list[Any], *, cloned: dict[int, ScriptScene], scenes: dict[UUID, ScriptScene]
) -> None:
    """段落按场次号落到新克隆的场次行上；场次号不在提交骨架内直接拒绝。"""
    number_of_scene = {scene_id: scene.scene_number for scene_id, scene in scenes.items()}
    for item in blocks:
        number = getattr(item, "scene_number", None)
        if not number:
            number = number_of_scene.get(getattr(item, "scene_id", None))
        if not number:
            continue
        number = int(number)
        if number not in cloned:
            raise ValidationError("段落归属的场次不在本次提交里", details={"scene_number": number})
        item.scene_id = cloned[number].id


def save_episode_blocks(
    db: Session,
    *,
    episode: Episode,
    blocks: list[Any],
    actor_user_id: UUID | None,
    scene_drafts: list[Any] | None = None,
) -> tuple[Script, ScriptVersion, dict]:
    """按集保存：一集尚无剧本或版本时按需建起，再走同一套段落保存规则。

    新建的版本本身就是第一版，段落直接写进它，不先落一版空壳再生成第二版。
    带场次骨架时，场次随段落一起克隆进新版本，读回即可按场还原整篇结构。
    """
    script = creation_repo.latest_script_of_episode(db, episode.id)
    if script is None:
        script = create_script(
            db, episode_id=episode.id, title=f"第 {episode.episode_number} 集正文"
        )
    version = creation_repo.latest_script_version(db, script.id)
    if version is not None:
        saved, meta = save_script_blocks(
            db,
            version=version,
            blocks=blocks,
            actor_user_id=actor_user_id,
            scene_drafts=scene_drafts,
        )
        return script, saved, meta

    version = create_script_version(
        db, script_id=script.id, content="", created_by=actor_user_id
    )
    cloned: dict[int, ScriptScene] = {}
    if scene_drafts:
        cloned = _clone_scene_drafts(db, version=version, drafts=scene_drafts)
        _bind_scenes(blocks, cloned=cloned, scenes={})
    scenes = {row.id: row for row in cloned.values()}
    _validate_blocks(blocks, scenes)
    _persist_blocks(db, version=version, blocks=blocks, scenes=scenes)
    return script, version, {
        "merged": False,
        "basedOn": version.version_number,
        "latestVersion": version.version_number,
        "blocks": len(blocks),
    }


def read_episode_script(db: Session, episode: Episode) -> dict:
    """按集读整篇正文：版本信息、按场分组的段落与未归场段落，供工作台直接铺成编辑器。"""
    empty = {
        "episode_id": str(episode.id),
        "script_id": None,
        "version_id": None,
        "version_number": None,
        "scenes": [],
        "unbound_blocks": [],
    }
    script = creation_repo.latest_script_of_episode(db, episode.id)
    if script is None:
        return empty
    version = creation_repo.latest_script_version(db, script.id)
    if version is None:
        return {**empty, "script_id": str(script.id)}
    scenes = creation_repo.list_script_scenes(db, version.id)
    blocks = creation_repo.list_script_blocks(db, version.id)
    grouped: dict[UUID, list[Any]] = {}
    unbound: list[Any] = []
    for row in blocks:
        if row.script_scene_id is None:
            unbound.append(row)
        else:
            grouped.setdefault(row.script_scene_id, []).append(row)
    payload = {
        "episode_id": str(episode.id),
        "script_id": str(script.id),
        "version_id": str(version.id),
        "version_number": version.version_number,
        "scenes": [
            {
                "scene_number": scene.scene_number,
                "location": scene.location,
                "time_of_day": scene.time_of_day,
                "summary": scene.summary,
                "blocks": grouped.get(scene.id, []),
            }
            for scene in scenes
        ],
        "unbound_blocks": unbound,
    }
    return payload


def create_production_asset(
    db: Session,
    *,
    kind: str,
    project_id: UUID,
    name: str,
    description: str = "",
    prop_kind: str = "",
    prop_owner: str = "",
    prop_state: str = "",
    scene_type: str = "",
    layout: str = "",
    lighting: str = "",
    color_tone: str = "",
    props_note: str = "",
) -> Any:
    model, _, _, _ = _asset_spec(kind)
    if creation_repo.project_asset_name_exists(db, model, project_id, name):
        raise conflict("Asset name already exists in this project", {"name": name})
    row = model(project_id=project_id, name=name, description=description)
    if kind == "scene":
        row.code = creation_repo.next_scene_code(db)
        # 建档时一次写全：这几项直接决定定稿页场景需求里有没有描述与状态变化。
        row.scene_type = scene_type.strip() or "内景"
        row.layout = layout.strip()
        row.lighting = lighting.strip()
        row.color_tone = color_tone.strip()
        row.props_note = props_note.strip()
    if kind == "prop":
        row.kind = prop_kind.strip() or PROP_KIND_DEFAULT
        row.owner = prop_owner.strip()
        row.state = prop_state.strip()
    return creation_repo.add_row(db, row)


def update_production_asset(
    db: Session,
    *,
    kind: str,
    asset_id: UUID,
    name: str,
    description: str = "",
    prop_kind: str = "",
    prop_owner: str = "",
    prop_state: str = "",
    scene_type: str = "",
    layout: str = "",
    lighting: str = "",
    color_tone: str = "",
    props_note: str = "",
) -> Any:
    """编辑已建好的场景或道具档案：整份覆盖，页面不用凑半份补丁。"""
    row = get_asset_or_404(db, kind, asset_id)
    clean_name = name.strip()
    if clean_name and clean_name != row.name:
        if creation_repo.project_asset_name_exists(db, type(row), row.project_id, clean_name):
            raise conflict("Asset name already exists in this project", {"name": clean_name})
        row.name = clean_name
    row.description = description
    if kind == "scene":
        row.scene_type = scene_type.strip() or "内景"
        row.layout = layout.strip()
        row.lighting = lighting.strip()
        row.color_tone = color_tone.strip()
        row.props_note = props_note.strip()
    if kind == "prop":
        row.kind = prop_kind.strip() or PROP_KIND_DEFAULT
        row.owner = prop_owner.strip()
        row.state = prop_state.strip()
    db.flush()
    return row


def create_production_asset_version(
    db: Session,
    *,
    kind: str,
    asset_id: UUID,
    appearance: str,
    prompt: str,
    reference_storage_key: str | None,
) -> Any:
    _, version_model, owner_column, _ = _asset_spec(kind)
    get_asset_or_404(db, kind, asset_id)
    version = version_model(
        **{owner_column.key: asset_id},
        version_number=next_version_number(db, version_model, owner_column, asset_id),
        appearance=appearance,
        prompt=prompt,
        reference_storage_key=reference_storage_key,
    )
    return creation_repo.add_row(db, version)


def create_storyboard(db: Session, *, episode_id: UUID, version_number: int) -> Storyboard:
    get_episode_or_404(db, episode_id)
    if creation_repo.storyboard_version_exists(db, episode_id, version_number):
        raise conflict("Storyboard version already exists", {"version_number": version_number})
    storyboard = Storyboard(episode_id=episode_id, version_number=version_number)
    return creation_repo.add_row(db, storyboard)


def create_shot(
    db: Session,
    *,
    storyboard_id: UUID,
    shot_number: int,
    scene_id: UUID | None = None,
    shot_size: str = "medium",
    description: str = "",
    duration_seconds: int = 0,
    camera_angle: str = "",
    camera_move: str = "",
    prompt: str = "",
    vfx_note: str = "",
    ambience_note: str = "",
) -> Shot:
    get_storyboard_or_404(db, storyboard_id)
    storyboard = get_storyboard_or_404(db, storyboard_id)
    if scene_id is not None:
        scene = get_scene_asset_or_404(db, scene_id)
        storyboard_project_id = project_of_episode(db, storyboard.episode_id)
        if scene.project_id != storyboard_project_id:
            raise permission_denied("A shot cannot reference a scene from another project")
    ensure_unique_shot_number(db, storyboard_id, shot_number)
    shot = Shot(
        storyboard_id=storyboard_id,
        scene_id=scene_id,
        shot_number=shot_number,
        shot_size=shot_size,
        description=description,
        duration_seconds=duration_seconds,
        camera_angle=camera_angle,
        camera_move=camera_move,
        prompt=prompt,
        vfx_note=vfx_note,
        ambience_note=ambience_note,
    )
    return creation_repo.add_row(db, shot)


def bulk_update_shot_grammar(
    db: Session,
    *,
    storyboard_id: UUID,
    patches: list[dict],
) -> dict:
    """批量维护镜头语法：固化后的计划版本不接受批量改写。

    只更新调用方给出的字段，未给出的保持原值；任何一条镜头不属于该计划版本
    都整批拒绝，避免跨集误写。
    """
    storyboard = get_storyboard_or_404(db, storyboard_id)
    if storyboard.locked_at is not None:
        raise ConflictError(
            "A frozen plan version cannot be edited",
            code="plan_already_frozen",
        )
    shots = {shot.id: shot for shot in creation_repo.list_shots(db, storyboard.id)}
    editable = ("shot_size", "duration_seconds", "camera_angle", "camera_move")

    changed = 0
    updated: list[Shot] = []
    for patch in patches:
        shot = shots.get(patch["shot_id"])
        if shot is None:
            raise ValidationError(
                "Shot does not belong to this plan version",
                code="shot_not_in_storyboard",
                details={"shot_id": str(patch["shot_id"])},
            )
        touched = False
        for field in editable:
            value = patch.get(field)
            if value is None:
                continue
            if getattr(shot, field) != value:
                setattr(shot, field, value)
                touched = True
        if touched:
            changed += 1
        updated.append(shot)

    return {"shots": updated, "updated": len(updated), "changed": changed}


def create_shot_contract(
    db: Session, *, shot_id: UUID, payload: dict, created_by: UUID | None
) -> ShotContract:
    get_shot_or_404(db, shot_id)
    contract = ShotContract(
        shot_id=shot_id,
        version_number=next_version_number(db, ShotContract, ShotContract.shot_id, shot_id),
        payload=payload,
        created_by=created_by,
    )
    return creation_repo.add_row(db, contract)

# --- script review ------------------------------------------------------------


def review_script_version(
    db: Session,
    version: ScriptVersion,
    *,
    project: Project,
    decision: str,
    reason: str,
    actor_user_id: UUID,
    permissions: frozenset[str],
    request_id: str | None = None,
) -> tuple[ScriptReview, dict]:
    """Review one script version and move the project in the same transaction.

    The version row has a database-level unique review, so a repeated or racing
    approval cannot move the project twice. The caller commits once, after both
    the review row and the state transition (plus audit) are written.
    """
    existing = creation_repo.get_script_review(db, version.id)
    if existing is not None:
        raise AppError(
            "该剧本版本已完成审核，不能重复提交",
            code=ErrorCode.REVIEW_ALREADY_DECIDED,
            status_code=409,
            details={"script_version_id": str(version.id), "decision": existing.decision},
        )

    current = normalize_status(project.status)
    if current != "待剧本审核":
        raise AppError(
            f"项目状态「{current}」不允许剧本审核",
            code=ErrorCode.ILLEGAL_TRANSITION,
            status_code=409,
            details={"status": current, "action": "reviewScript"},
        )

    reason_text = (reason or "").strip()
    if decision == "approve":
        pending = collect_pending_items(db, version)
        if pending:
            raise AppError(
                "正文还有待处理项，请改完后再提交审核",
                code=ErrorCode.SCRIPT_PENDING_ITEMS,
                status_code=409,
                details={
                    "script_version_id": str(version.id),
                    "version_number": version.version_number,
                    "items": pending,
                    "total": len(pending),
                },
            )
    action = "approveScript" if decision == "approve" else "rejectScript"
    review = ScriptReview(
        project_id=project.id,
        script_id=version.script_id,
        script_version_id=version.id,
        decision=decision,
        reason=reason_text,
        actor_user_id=actor_user_id,
    )
    creation_repo.add_row(db, review)

    version.status = "approved" if decision == "approve" else "rejected"
    script = get_script_or_404(db, version.script_id)
    script.status = version.status

    transition = projects_service.transition_project(
        db,
        project,
        action=action,
        reason=reason_text,
        expected_state=None,
        permissions=permissions,
        actor_user_id=actor_user_id,
        request_id=request_id,
    )
    db.flush()
    return review, transition

# --- creative briefs & plans --------------------------------------------------

# 规则拼装的三套可比方向：可复现、零外部依赖，回执里用 engine 标注生成方式。
_PLAN_TEMPLATES: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "强钩子反转",
        "开场即冲突，第一分钟完成身份反转",
        "反转",
        "冷开场抛出无法解释的证据",
        "反转密度过高会削弱人物动机",
    ),
    (
        "情绪共鸣",
        "用真实处境换取代入感与转发意愿",
        "共鸣",
        "一次被误解的选择作为开场",
        "情绪铺陈偏慢，前两集留存承压",
    ),
    (
        "悬念追更",
        "每集结尾留可验证的悬念钩子",
        "悬念",
        "给出物件特写但暂不解释来源",
        "悬念兑现延迟容易引发弃剧",
    ),
)

PLAN_ENGINE = "规则拼装"


def _digest(text: str, fallback: str) -> str:
    """取创意的第一小段作为方案标题基座，保证同一输入得到同一结果。"""
    cleaned = (text or "").strip()
    for separator in ("，", "。", "；", "、", "\n", " ", ","):
        cleaned = cleaned.split(separator)[0]
    return cleaned[:14] or fallback or "本项目"


def serialize_brief(brief: Any) -> dict:
    return {
        "id": brief.code,
        "record": str(brief.id),
        "project": str(brief.project_id),
        "genre": brief.genre,
        "audience": brief.audience,
        "style": brief.style,
        "constraints": brief.constraints,
        "duration": brief.duration,
        "ratio": brief.ratio,
        "language": brief.language,
        "mode": brief.mode,
        "note": brief.note,
        "status": brief.status,
        "at": brief.created_at.isoformat() if brief.created_at else None,
    }


def serialize_plan(plan: Any) -> dict:
    return {
        "id": plan.code,
        "record": str(plan.id),
        "title": plan.title,
        "selling": plan.selling,
        "theme": plan.theme,
        "hook": plan.hook,
        "risk": plan.risk,
        "score": plan.score,
        "chosen": plan.status == "已选定",
        "status": plan.status,
        "engine": plan.engine,
    }


def create_brief(
    db: Session, project: Project, payload: dict, *, actor_user_id: UUID | None
) -> Any:
    """写入一份创意简报，编号在项目内递增，便于人工追溯。"""
    sequence = creation_repo.count_rows(db, CreativeBrief, project.id) + 1
    brief = CreativeBrief(
        project_id=project.id,
        code=f"BR-{project.code}-{sequence:03d}",
        genre=payload.get("genre", ""),
        audience=payload.get("audience", ""),
        style=payload.get("style", ""),
        constraints=payload.get("constraints", ""),
        duration=payload.get("duration", ""),
        ratio=payload.get("ratio", ""),
        language=payload.get("language", ""),
        mode=payload.get("mode", ""),
        note=payload.get("note", ""),
        status=payload.get("status", "已确认"),
        created_by=actor_user_id,
    )
    return creation_repo.add_row(db, brief)


def generate_plans(
    db: Session,
    project: Project,
    *,
    idea: str,
    brief_code: str | None,
    count: int,
    actor_user_id: UUID | None,
) -> list[Any]:
    """按简报与创意生成可比方向；重复调用会追加一批新的候选。"""
    brief = None
    if brief_code:
        brief = creation_repo.get_brief_by_code(db, brief_code)
        if brief is None or brief.project_id != project.id:
            raise not_found("Creative brief not found")
    else:
        brief = creation_repo.latest_brief(db, project.id)
    seed = _digest(idea, brief.genre if brief else "")
    existing = creation_repo.count_rows(db, CreativePlan, project.id)
    rows: list[Any] = []
    for index in range(count):
        name, selling, theme, hook, risk = _PLAN_TEMPLATES[index % len(_PLAN_TEMPLATES)]
        round_no = index // len(_PLAN_TEMPLATES)
        suffix = f"·方案{round_no + 1}" if round_no else ""
        plan = CreativePlan(
            project_id=project.id,
            brief_id=brief.id if brief else None,
            code=f"CP-{project.code}-{existing + index + 1:03d}",
            title=f"{seed}·{name}{suffix}",
            selling=selling,
            theme=theme,
            hook=hook,
            risk=risk,
            score=max(60, 86 - index * 3),
            engine=PLAN_ENGINE,
            status="候选",
            created_by=actor_user_id,
        )
        rows.append(creation_repo.add_row(db, plan))
    return rows


def select_plan(db: Session, project: Project, code: str, *, actor_user_id: UUID | None) -> Any:
    """选定一套方向，其余已选定方案自动作废，保证唯一基准。"""
    plan = creation_repo.get_plan_by_code(db, code)
    if plan is None or plan.project_id != project.id:
        raise not_found("Creative plan not found")
    for other in creation_repo.list_plans(db, project.id):
        if other.id != plan.id and other.status == "已选定":
            other.status = "已作废"
    plan.status = "已选定"
    db.flush()
    return plan


def latest_script_version(db: Session, script_id: UUID) -> ScriptVersion | None:
    versions = creation_repo.list_script_versions(db, script_id)
    return versions[-1] if versions else None


def create_blank_script(
    db: Session,
    project: Project,
    *,
    episode_number: int | None,
    title: str | None,
    note: str,
    actor_user_id: UUID | None,
) -> tuple[Script, ScriptVersion]:
    """空白剧本落在指定集，未指定则用第一集，项目还没有分集时自动建第一集。"""
    episodes = creation_repo.list_episodes(db, project.id)
    episode = next(
        (row for row in episodes if row.episode_number == episode_number), None
    ) if episode_number else (episodes[0] if episodes else None)
    if episode is None:
        number = episode_number or 1
        episode = create_episode(
            db, project_id=project.id, episode_number=number, title=f"第 {number} 集"
        )
    script = create_script(
        db,
        episode_id=episode.id,
        title=(title or "").strip() or f"{episode.title} 剧本",
    )
    version = create_script_version(
        db, script_id=script.id, content=(note or "").strip(), created_by=actor_user_id
    )
    return script, version

def _candidate_rows(db: Session, shot: Shot, capability: str | None) -> list:
    """镜头候选：只认真正属于这个镜头的生成任务，按时间倒序给最近尝试。"""
    from app.domains.generation.models import GenerationTask

    query = select(GenerationTask).where(
        GenerationTask.request_payload["shot_id"].astext == str(shot.id)
    )
    if capability:
        query = query.where(GenerationTask.capability == capability)
    return list(
        db.scalars(query.order_by(GenerationTask.created_at.desc()).limit(50))
    )


def serialize_shot_candidate(task: Any, shot: Shot) -> dict[str, Any]:
    """候选产物口径：能不能入库、能不能选中，都在这一条里说清。"""
    from app.infrastructure import storage

    output = task.result_payload or {}
    storage_key = str(output.get("storage_key") or "")
    # 库里记了 key 不等于有产物：mock 与失败重试都会留下空头，只有文件真在才算可入库。
    has_file = bool(storage_key) and storage.exists(storage_key)
    return {
        "task_id": str(task.id),
        "id": f"GN-{str(task.id)[:8].upper()}",
        "capability": task.capability,
        "status": task.status,
        "provider": task.provider_code,
        "model": task.model_code,
        "attempts": task.attempt_count,
        "storage_key": storage_key,
        "checksum": str(output.get("checksum") or ""),
        "size_bytes": int(output.get("size_bytes") or 0),
        "mime_type": str(output.get("mime_type") or ""),
        "duration_seconds": output.get("duration_seconds"),
        "materialized": has_file,
        "selectable": task.status == "succeeded" and has_file,
        "selected": shot.selected_task_id == task.id,
        "created_at": task.created_at.isoformat() if task.created_at else "",
        "finished_at": task.finished_at.isoformat() if task.finished_at else "",
    }


def list_shot_candidates(
    db: Session, shot_id: UUID, capability: str | None = None
) -> list[dict[str, Any]]:
    shot = get_shot_or_404(db, shot_id)
    return [
        serialize_shot_candidate(task, shot)
        for task in _candidate_rows(db, shot, capability)
    ]


def select_shot_candidate(
    db: Session, shot_id: UUID, task_id: UUID, actor_user_id: UUID | None
) -> dict[str, Any]:
    """选中候选：要求任务成功且产物已落盘，重复选中同一任务视为幂等成功。"""
    from app.domains.generation.models import GenerationTask
    from app.infrastructure import storage

    shot = get_shot_or_404(db, shot_id)
    task = db.scalar(
        select(GenerationTask).where(
            GenerationTask.id == task_id,
            GenerationTask.request_payload["shot_id"].astext == str(shot.id),
        )
    )
    if task is None:
        raise not_found("Generation candidate not found for this shot")
    output = task.result_payload or {}
    materialized_key = str(output.get("storage_key") or "")
    if task.status != "succeeded":
        raise ConflictError(
            "Candidate task has not succeeded yet",
            code="CANDIDATE_NOT_READY",
            details={"task": str(task.id), "status": task.status},
        )
    if not materialized_key or not storage.exists(materialized_key):
        raise ConflictError(
            "Candidate task produced no materialized artifact",
            code="CANDIDATE_NOT_MATERIALIZED",
            details={"task": str(task.id)},
        )
    if shot.selected_task_id != task.id:
        shot.selected_task_id = task.id
        shot.selected_at = datetime.now(UTC)
        shot.selected_by = actor_user_id
        db.flush()
    candidate = serialize_shot_candidate(task, shot)
    candidate["timeline"] = _attach_selected_artifact(
        db, shot=shot, output=output, actor_user_id=actor_user_id
    )
    return candidate


def _attach_selected_artifact(
    db: Session, *, shot: Any, output: dict, actor_user_id: UUID | None
) -> dict:
    """选中候选后顺手把成片挂进该集草稿时间线，省掉「再手动传一次成片」。

    回填失败不影响选中本身：返回里说明原因，界面照常提示已选用。
    """
    from app.domains.assets import service as assets_service
    from app.domains.creation.models import Episode, Storyboard
    from app.domains.delivery import service as delivery_service
    from app.domains.projects.models import Project

    storyboard = db.get(Storyboard, shot.storyboard_id)
    episode = db.get(Episode, storyboard.episode_id) if storyboard is not None else None
    project = db.get(Project, episode.project_id) if episode is not None else None
    if episode is None or project is None:
        return {"applied": False, "reason": "镜头没有归属分集，未回填时间线"}

    storage_key = str(output.get("storage_key") or "")
    try:
        asset = assets_service.ensure_generated_asset(
            db,
            project=project,
            storage_key=storage_key,
            mime_type=str(output.get("mime_type") or ""),
            size_bytes=int(output.get("size_bytes") or 0),
            checksum=str(output.get("checksum") or ""),
            label=f"{project.code} 第 {episode.episode_number} 集 镜头 {shot.shot_number:02d}",
            actor_user_id=actor_user_id,
            episode_number=episode.episode_number,
        )
    except Exception as error:  # noqa: BLE001 - 素材入库失败只影响回填，不影响选中
        get_logger(__name__).warning(
            "autofill asset failed: shot=%s storage_key=%s error=%s",
            shot.id,
            storage_key,
            error,
        )
        return {"applied": False, "reason": "产物未能登记为素材，未回填时间线"}

    try:
        result = delivery_service.attach_shot_artifact(
            db,
            project=project,
            episode_number=episode.episode_number,
            shot_number=shot.shot_number,
            shot_label=f"SH-{shot.shot_number:02d}",
            asset_code=asset.code,
            duration_ms=max(int(shot.duration_seconds or 0) * 1000, 3000),
            actor_user_id=actor_user_id,
        )
    except Exception:  # noqa: BLE001 - 时间线侧限制（如冻结）不应让选中失败
        return {"applied": False, "reason": "时间线未处于可编辑状态，本次未回填"}
    result["asset"] = asset.code
    return result

