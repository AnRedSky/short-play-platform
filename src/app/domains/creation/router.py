"""Creation HTTP contract: episodes, story, script, production assets, shots."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.domains.audit import service as audit_service
from app.domains.creation import readiness, visual_baseline
from app.domains.creation import repository as creation_repo
from app.domains.creation import service as creation_service
from app.domains.creation.pending import collect_pending_items, pending_summary
from app.domains.creation.schemas import (
    AssetCreate,
    AssetDetailRead,
    AssetRead,
    AssetUpdate,
    AssetVersionCreate,
    AssetVersionRead,
    BlankScriptCreate,
    CharacterBaselineApply,
    CharacterBaselineCreate,
    CharacterCreate,
    CreativeBriefCreate,
    CreativePlanGenerate,
    CreativePlanSelect,
    EpisodeCreate,
    EpisodeRead,
    EpisodeScriptSave,
    EpisodeUpdate,
    ScriptBlockRead,
    ScriptBlocksSave,
    ScriptCreate,
    ScriptDialogueCreate,
    ScriptDialogueRead,
    ScriptRead,
    ScriptReviewCreate,
    ScriptReviewQuick,
    ScriptReviewRead,
    ScriptSceneCreate,
    ScriptSceneRead,
    ScriptVersionCreate,
    ScriptVersionRead,
    ShotContractCreate,
    ShotContractRead,
    ShotCreate,
    ShotGrammarBatch,
    ShotRead,
    StoryBibleCreate,
    StoryBibleRead,
    StoryboardCreate,
    StoryboardRead,
    StoryCreate,
    StoryRead,
    UnfreezeDecision,
    UnfreezeRequestCreate,
)
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.domains.quality import queries as quality_queries
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, ValidationError, not_found, validation_error
from app.public.schemas import envelope

router = APIRouter(tags=["creation"])


def _access(
    db: Session, principal: Principal, project_id: UUID, *, need: str = "project.read"
):
    return projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=need,
    )


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _episode_payload(
    episode, counts: dict | None = None, quality: dict | None = None
) -> dict:
    """分集回执：基础字段加场次、镜头两项统计与最近一次单集质检结论。

    统计与质检都可能没有（还没排场次、还没跑过质检），一律回空值，由页面显示为未开始。
    """
    payload = EpisodeRead.model_validate(episode).model_dump(mode="json")
    payload["scenes"] = (counts or {}).get("scenes")
    payload["shots"] = (counts or {}).get("shots")
    payload["qc"] = (quality or {}).get("qc")
    payload["qcAt"] = (quality or {}).get("at")
    return payload


def _project_ref(
    db: Session,
    principal: Principal,
    ref: str,
    *,
    need: str = "project.read",
    for_update: bool = False,
):
    """创作入口统一按业务编号或 UUID 解析项目，并一次完成访问校验。"""
    try:
        project_id = UUID(ref)
    except ValueError:
        row = projects_repo.get_project_by_code(db, principal.organization_id, ref)
        if row is None:
            raise not_found("Project not found") from None
        project_id = row.id
    return projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=need,
        for_update=for_update,
    )


# --- episodes -----------------------------------------------------------------


@router.get("/projects/{project_id}/shots")
def list_project_shots(
    project_id: UUID,
    episode_number: int | None = None,
    status: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """项目镜头清单：每集取最新分镜版本，导演与配音页面共用同一口径。"""
    project = _access(db, principal, project_id)
    rows = creation_service.list_project_shots(
        db, project=project, episode_number=episode_number, status=status, limit=limit
    )
    return envelope(rows, {"total": len(rows)})


@router.get("/projects/{project_id}/episodes")
def list_episodes(
    project_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id)
    rows = creation_service.list_episodes(
        db, project_id, offset=(page - 1) * page_size, limit=page_size
    )
    counts = creation_service.episode_content_counts(db, project_id)
    quality = quality_queries.latest_episode_results(db, project_id)
    return envelope(
        [
            _episode_payload(row, counts.get(row.episode_number), quality.get(row.episode_number))
            for row in rows
        ],
        {"page": page, "page_size": page_size},
    )


@router.post("/projects/{project_id}/episodes", status_code=201)
def create_episode(
    project_id: UUID,
    payload: EpisodeCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id, need="creation.write")
    episode = creation_service.create_episode(
        db,
        project_id=project_id,
        episode_number=payload.episode_number,
        title=payload.title,
        synopsis=payload.synopsis,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="episode.created",
        resource_type="episode",
        resource_id=str(episode.id),
        request_id=_request_id(request),
        details={"episode_number": episode.episode_number},
    )
    db.commit()
    return envelope(_episode_payload(episode))


@router.get("/episodes/{episode_id}")
def read_episode(
    episode_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    episode = creation_service.get_episode_or_404(db, episode_id)
    _access(db, principal, episode.project_id)
    counts = creation_service.episode_content_counts(db, episode.project_id)
    quality = quality_queries.latest_episode_results(db, episode.project_id)
    return envelope(
        _episode_payload(
            episode, counts.get(episode.episode_number), quality.get(episode.episode_number)
        )
    )


@router.patch("/episodes/{episode_id}")
def update_episode(
    episode_id: UUID,
    payload: EpisodeUpdate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """改分集片名与简介：剪辑补建出来的集会叫「第 N 集」，这里给它起真正的名字。"""
    episode = creation_service.get_episode_or_404(db, episode_id)
    _access(db, principal, episode.project_id, need="creation.write")
    changes = payload.changes()
    if not changes:
        raise validation_error("没有要改的字段", {"fields": []})
    creation_service.update_episode(db, episode, changes)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="episode.updated",
        resource_type="episode",
        resource_id=str(episode.id),
        request_id=_request_id(request),
        details={"episode_number": episode.episode_number, "fields": sorted(changes)},
    )
    db.commit()
    db.refresh(episode)
    counts = creation_service.episode_content_counts(db, episode.project_id)
    quality = quality_queries.latest_episode_results(db, episode.project_id)
    return envelope(
        _episode_payload(
            episode, counts.get(episode.episode_number), quality.get(episode.episode_number)
        )
    )


# --- stories and story bible --------------------------------------------------


@router.get("/projects/{project_id}/stories")
def list_stories(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id)
    rows = creation_service.list_stories(db, project_id)
    return envelope([StoryRead.model_validate(row).model_dump(mode="json") for row in rows])


@router.post("/projects/{project_id}/stories", status_code=201)
def create_story(
    project_id: UUID,
    payload: StoryCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id, need="creation.write")
    story = creation_service.create_story(
        db,
        project_id=project_id,
        title=payload.title,
        logline=payload.logline,
        synopsis=payload.synopsis,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="story.created",
        resource_type="story",
        resource_id=str(story.id),
        request_id=_request_id(request),
    )
    db.commit()
    return envelope(StoryRead.model_validate(story).model_dump(mode="json"))


@router.get("/projects/{project_id}/story-bibles")
def list_story_bibles(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id)
    rows = creation_service.list_story_bibles(db, project_id)
    return envelope([StoryBibleRead.model_validate(row).model_dump(mode="json") for row in rows])


@router.post("/projects/{project_id}/story-bibles", status_code=201)
def create_story_bible(
    project_id: UUID,
    payload: StoryBibleCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id, need="creation.write")
    bible = creation_service.create_story_bible(
        db, project_id=project_id, content=payload.content, created_by=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="story_bible.version_created",
        resource_type="story_bible",
        resource_id=str(bible.id),
        request_id=_request_id(request),
        details={"version_number": bible.version_number},
    )
    db.commit()
    return envelope(StoryBibleRead.model_validate(bible).model_dump(mode="json"))


# --- scripts ------------------------------------------------------------------


@router.post("/episodes/{episode_id}/scripts", status_code=201)
def create_script(
    episode_id: UUID,
    payload: ScriptCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(
        db, principal, creation_service.project_of_episode(db, episode_id), need="creation.write"
    )
    script = creation_service.create_script(db, episode_id=episode_id, title=payload.title)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="script.created",
        resource_type="script",
        resource_id=str(script.id),
        request_id=_request_id(request),
    )
    db.commit()
    return envelope(ScriptRead.model_validate(script).model_dump(mode="json"))


@router.get("/scripts/{script_id}/versions")
def list_script_versions(
    script_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, creation_service.project_of_script(db, script_id))
    rows = creation_service.list_script_versions(db, script_id)
    return envelope([ScriptVersionRead.model_validate(row).model_dump(mode="json") for row in rows])


@router.post("/scripts/{script_id}/versions", status_code=201)
def create_script_version(
    script_id: UUID,
    payload: ScriptVersionCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(
        db, principal, creation_service.project_of_script(db, script_id), need="creation.write"
    )
    version = creation_service.create_script_version(
        db, script_id=script_id, content=payload.content, created_by=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="script.version_created",
        resource_type="script_version",
        resource_id=str(version.id),
        request_id=_request_id(request),
        details={"script_id": str(script_id), "version_number": version.version_number},
    )
    db.commit()
    return envelope(ScriptVersionRead.model_validate(version).model_dump(mode="json"))


@router.get("/script-versions/{version_id}/blocks")
def list_script_blocks(
    version_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """读一版正文的段落序列：跨设备读写以此为唯一数据源。"""
    _access(db, principal, creation_service.project_of_script_version(db, version_id))
    rows = creation_service.list_script_blocks(db, version_id)
    return envelope(
        [ScriptBlockRead.model_validate(row).model_dump(mode="json") for row in rows]
    )


@router.get("/script-versions/{version_id}/pending-items")
def list_script_pending_items(
    version_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """审核前的待处理项清单：未绑定人物、空场次、超时长，逐项带定位信息。"""
    _access(db, principal, creation_service.project_of_script_version(db, version_id))
    version = creation_service.get_script_version_or_404(db, version_id)
    items = collect_pending_items(db, version)
    return envelope({"version_id": str(version.id), "items": items, **pending_summary(items)})


@router.post("/script-versions/{version_id}/blocks", status_code=201)
def save_script_blocks(
    version_id: UUID,
    payload: ScriptBlocksSave,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """按段保存正文：生成新版本，旧版本保持不可变，已有审核结论的版本拒绝改写。"""
    _access(
        db,
        principal,
        creation_service.project_of_script_version(db, version_id),
        need="creation.write",
    )
    version = creation_service.get_script_version_or_404(db, version_id)
    base = version
    if payload.base_version_id is not None and payload.base_version_id != version.id:
        base = creation_service.get_script_version_or_404(db, payload.base_version_id)
        if base.script_id != version.script_id:
            raise AppError(
                "基准版本不属于同一份剧本",
                code=ErrorCode.VALIDATION_ERROR,
                status_code=422,
                details={"base_version_id": str(base.id), "script_id": str(version.script_id)},
            )
    saved, meta = creation_service.save_script_blocks(
        db,
        version=version,
        blocks=payload.blocks,
        actor_user_id=principal.user.id,
        base=base,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="script.blocks_saved",
        resource_type="script_version",
        resource_id=str(saved.id),
        request_id=_request_id(request),
        details={
            "source_version": str(base.id),
            "version_number": saved.version_number,
            "blocks": len(payload.blocks),
            "merged": meta["merged"],
            "note": payload.note,
        },
    )
    db.commit()
    db.refresh(saved)
    rows = creation_service.list_script_blocks(db, saved.id)
    return envelope(
        {
            "version": ScriptVersionRead.model_validate(saved).model_dump(mode="json"),
            "blocks": [
                ScriptBlockRead.model_validate(row).model_dump(mode="json") for row in rows
            ],
            "merge": meta,
        }
    )


@router.get("/episodes/{episode_id}/script-blocks")
def read_episode_script_blocks(
    episode_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """按集读整篇正文：场次骨架与段落一起给出，工作台据此直接铺开编辑器。"""
    _access(db, principal, creation_service.project_of_episode(db, episode_id))
    episode = creation_service.get_episode_or_404(db, episode_id)
    payload = creation_service.read_episode_script(db, episode)
    return envelope(
        {
            **payload,
            "scenes": [
                {
                    **scene,
                    "blocks": [
                        ScriptBlockRead.model_validate(row).model_dump(mode="json")
                        for row in scene["blocks"]
                    ],
                }
                for scene in payload["scenes"]
            ],
            "unbound_blocks": [
                ScriptBlockRead.model_validate(row).model_dump(mode="json")
                for row in payload["unbound_blocks"]
            ],
        }
    )


@router.post("/episodes/{episode_id}/script-blocks", status_code=201)
def save_episode_script_blocks(
    episode_id: UUID,
    payload: EpisodeScriptSave,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """按集保存正文：一集还没有剧本或版本时自动建起，保存后同样落到新版本。

    带场次骨架时场次随段落克隆进新版本，下一次读回即可按场还原，不再依赖旧版场次。
    """
    _access(
        db,
        principal,
        creation_service.project_of_episode(db, episode_id),
        need="creation.write",
    )
    if not payload.blocks:
        raise AppError(
            "正文不能是空的",
            code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            details={"fields": ["blocks"]},
        )
    episode = creation_service.get_episode_or_404(db, episode_id)
    script, saved, meta = creation_service.save_episode_blocks(
        db,
        episode=episode,
        blocks=payload.blocks,
        actor_user_id=principal.user.id,
        scene_drafts=payload.scenes,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="script.blocks_saved",
        resource_type="script_version",
        resource_id=str(saved.id),
        request_id=_request_id(request),
        details={
            "episode_id": str(episode.id),
            "script_id": str(script.id),
            "version_number": saved.version_number,
            "blocks": len(payload.blocks),
            "scenes": len(payload.scenes),
            "note": payload.note,
        },
    )
    db.commit()
    db.refresh(saved)
    rows = creation_service.list_script_blocks(db, saved.id)
    return envelope(
        {
            "episode_id": str(episode.id),
            "script_id": str(script.id),
            "version": ScriptVersionRead.model_validate(saved).model_dump(mode="json"),
            "blocks": [
                ScriptBlockRead.model_validate(row).model_dump(mode="json") for row in rows
            ],
            "merge": meta,
        }
    )


@router.get("/scripts/{script_id}/reviews")
def list_script_reviews(
    script_id: UUID,
    principal: Principal = Depends(require_permission("script.review")),
    db: Session = Depends(get_db),
) -> dict:
    _access(
        db,
        principal,
        creation_service.project_of_script(db, script_id),
        need="script.review",
    )
    rows = creation_service.list_script_reviews(db, script_id)
    return envelope([ScriptReviewRead.model_validate(row).model_dump(mode="json") for row in rows])


@router.post("/script-versions/{version_id}/reviews", status_code=201)
def review_script_version(
    version_id: UUID,
    payload: ScriptReviewCreate,
    request: Request,
    principal: Principal = Depends(require_permission("script.review")),
    db: Session = Depends(get_db),
) -> dict:
    project_id = creation_service.project_of_script_version(db, version_id)
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="script.review",
        for_update=True,
    )
    version = creation_service.get_script_version_or_404(db, version_id)
    try:
        review, transition = creation_service.review_script_version(
            db,
            version,
            project=project,
            decision=payload.decision,
            reason=payload.reason,
            actor_user_id=principal.user.id,
            permissions=principal.permissions,
            request_id=_request_id(request),
        )
        audit_service.record(
            db,
            actor_user_id=principal.user.id,
            action="script.reviewed",
            resource_type="script_review",
            resource_id=str(review.id),
            request_id=_request_id(request),
            details={
                "script_id": str(review.script_id),
                "script_version_id": str(version_id),
                "decision": review.decision,
                "project_id": str(project.id),
            },
        )
        # One commit for review row, script/version status, project transition and audit.
        db.commit()
    except Exception:
        db.rollback()
        raise
    return envelope(
        {
            "review": ScriptReviewRead.model_validate(review).model_dump(mode="json"),
            "transition": transition,
        }
    )


# --- creative briefs, plans & quick script entry -------------------------------


@router.post("/briefs", status_code=201)
def create_brief(
    payload: CreativeBriefCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project_ref(db, principal, payload.project, need="creation.write")
    brief = creation_service.create_brief(
        db,
        project,
        payload.model_dump(exclude={"project"}),
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="creative_brief.created",
        resource_type="creative_brief",
        resource_id=str(brief.id),
        request_id=_request_id(request),
        details={"project_id": str(project.id), "code": brief.code, "mode": brief.mode},
    )
    db.commit()
    return envelope(creation_service.serialize_brief(brief))


@router.post("/creative-plans/generate", status_code=201)
def generate_creative_plans(
    payload: CreativePlanGenerate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project_ref(db, principal, payload.project, need="creation.write")
    rows = creation_service.generate_plans(
        db,
        project,
        idea=payload.idea,
        brief_code=payload.brief,
        count=payload.count,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="creative_plan.generated",
        resource_type="creative_plan",
        resource_id=str(project.id),
        request_id=_request_id(request),
        details={"project_id": str(project.id), "count": len(rows)},
    )
    db.commit()
    return envelope(
        [creation_service.serialize_plan(row) for row in rows],
        meta={"engine": creation_service.PLAN_ENGINE, "count": len(rows)},
    )


@router.post("/creative-plans/{code}/select")
def select_creative_plan(
    code: str,
    payload: CreativePlanSelect,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project_ref(db, principal, payload.project, need="creation.write")
    plan = creation_service.select_plan(
        db, project, code, actor_user_id=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="creative_plan.selected",
        resource_type="creative_plan",
        resource_id=str(plan.id),
        request_id=_request_id(request),
        details={"project_id": str(project.id), "code": plan.code},
    )
    db.commit()
    return envelope(creation_service.serialize_plan(plan))


@router.post("/scripts/blank", status_code=201)
def create_blank_script(
    payload: BlankScriptCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project_ref(db, principal, payload.project, need="creation.write")
    script, version = creation_service.create_blank_script(
        db,
        project,
        episode_number=payload.episode,
        title=payload.title,
        note=payload.note,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="script.blank_created",
        resource_type="script",
        resource_id=str(script.id),
        request_id=_request_id(request),
        details={"project_id": str(project.id), "title": script.title},
    )
    db.commit()
    data = ScriptRead.model_validate(script).model_dump(mode="json")
    data["version"] = ScriptVersionRead.model_validate(version).model_dump(mode="json")
    data["project"] = project.code
    return envelope(data)


@router.post("/scripts/{script_id}/review")
def review_script(
    script_id: UUID,
    payload: ScriptReviewQuick,
    request: Request,
    principal: Principal = Depends(require_permission("script.review")),
    db: Session = Depends(get_db),
) -> dict:
    """工作台一键审核：通过/退回映射为既有审核决策，走同一状态机。"""
    project_id = creation_service.project_of_script(db, script_id)
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="script.review",
        for_update=True,
    )
    version = creation_service.latest_script_version(db, script_id)
    if version is None:
        raise not_found("Script version not found")
    decision = "approve" if payload.result == "通过" else "reject"
    try:
        review, transition = creation_service.review_script_version(
            db,
            version,
            project=project,
            decision=decision,
            reason=payload.note,
            actor_user_id=principal.user.id,
            permissions=principal.permissions,
            request_id=_request_id(request),
        )
        audit_service.record(
            db,
            actor_user_id=principal.user.id,
            action="script.reviewed",
            resource_type="script_review",
            resource_id=str(review.id),
            request_id=_request_id(request),
            details={
                "script_id": str(script_id),
                "script_version_id": str(version.id),
                "decision": review.decision,
                "project_id": str(project.id),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return envelope(
        {
            "review": ScriptReviewRead.model_validate(review).model_dump(mode="json"),
            "transition": transition,
        }
    )


@router.get("/script-versions/{version_id}/scenes")
def list_script_scenes(
    version_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, creation_service.project_of_script_version(db, version_id))
    rows = creation_service.list_script_scenes(db, version_id)
    return envelope([ScriptSceneRead.model_validate(row).model_dump(mode="json") for row in rows])


@router.post("/script-versions/{version_id}/scenes", status_code=201)
def create_script_scene(
    version_id: UUID,
    payload: ScriptSceneCreate,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(
        db,
        principal,
        creation_service.project_of_script_version(db, version_id),
        need="creation.write",
    )
    scene = creation_service.create_script_scene(
        db,
        version_id=version_id,
        scene_number=payload.scene_number,
        location=payload.location,
        time_of_day=payload.time_of_day,
        summary=payload.summary,
    )
    db.commit()
    return envelope(ScriptSceneRead.model_validate(scene).model_dump(mode="json"))


@router.post("/script-scenes/{scene_id}/dialogues", status_code=201)
def create_dialogue(
    scene_id: UUID,
    payload: ScriptDialogueCreate,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(
        db,
        principal,
        creation_service.project_of_script_scene(db, scene_id),
        need="creation.write",
    )
    dialogue = creation_service.create_dialogue(
        db,
        scene_id=scene_id,
        order_number=payload.order_number,
        character_name=payload.character_name,
        content=payload.content,
    )
    db.commit()
    return envelope(ScriptDialogueRead.model_validate(dialogue).model_dump(mode="json"))


# --- production assets: characters, scenes, props -----------------------------


@router.get("/projects/{project_id}/characters")
def list_characters(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id)
    return envelope(
        [
            creation_service.serialize_character(db, row)
            for row in creation_service.list_project_assets(db, "character", project_id)
        ]
    )


@router.post("/projects/{project_id}/characters", status_code=201)
def create_character(
    project_id: UUID,
    payload: CharacterCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """角色创建：档案字段逐项落库，重名在服务层直接拒绝。"""
    _access(db, principal, project_id, need="creation.write")
    character = creation_service.create_character(db, project_id=project_id, payload=payload)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="character.created",
        resource_type="character",
        resource_id=str(character.id),
        request_id=_request_id(request),
        details={"name": character.name, "role": character.role},
    )
    db.commit()
    return envelope(creation_service.serialize_character(db, character))


@router.delete("/characters/{character_id}")
def delete_character(
    character_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """删除人物档案：只删档案与版本，场次与台词按姓名引用，不回写。"""
    character = creation_service.get_character_or_404(db, character_id)
    _access(db, principal, character.project_id, need="creation.write")
    creation_service.delete_character(db, character)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="character.deleted",
        resource_type="character",
        resource_id=str(character_id),
        request_id=_request_id(request),
    )
    db.commit()
    return envelope({"id": str(character_id), "deleted": True})


@router.post("/characters/{character_id}/versions", status_code=201)
def create_character_version(
    character_id: UUID,
    payload: AssetVersionCreate,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    return _create_asset_version(db, principal, "character", character_id, payload)


@router.get("/characters/{character_id}")
def read_character(
    character_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    character = creation_service.get_character_or_404(db, character_id)
    _access(db, principal, character.project_id)
    versions = creation_service.list_asset_versions(db, "character", character.id)
    return envelope(
        AssetDetailRead(
            **AssetRead.model_validate(character).model_dump(),
            versions=[AssetVersionRead.model_validate(v) for v in versions],
        ).model_dump(mode="json")
    )


@router.get("/projects/{project_id}/visual-baselines")
def list_visual_baselines(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """角色视觉基线概览：谁定了基线、覆盖几集、哪几集偏离。"""
    _access(db, principal, project_id)
    return envelope(visual_baseline.overview(db, project_id))


@router.post("/projects/{project_id}/characters/{character_id}/visual-baseline", status_code=201)
def create_visual_baseline(
    project_id: UUID,
    character_id: UUID,
    payload: CharacterBaselineCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """定角色视觉基线：钉素材或角色版本，新版本生效、旧版本自动转已取代。"""
    _access(db, principal, project_id, need="creation.write")
    character = creation_service.get_character_or_404(db, character_id)
    baseline = visual_baseline.upsert_baseline(
        db,
        project_id=project_id,
        character=character,
        character_version_id=payload.character_version_id,
        asset_id=payload.asset_id,
        note=payload.note,
        created_by=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="character.baseline.created",
        resource_type="character",
        resource_id=str(character_id),
        request_id=_request_id(request),
        details={
            "baseline_version": baseline.baseline_version,
            "checksum": baseline.checksum,
            "asset_id": str(baseline.asset_id) if baseline.asset_id else None,
        },
    )
    db.commit()
    return envelope(visual_baseline.serialize_baseline(db, baseline, with_links=True))


@router.get("/projects/{project_id}/characters/{character_id}/visual-baseline")
def read_visual_baseline(
    project_id: UUID,
    character_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """读角色基线：当前生效版本带逐集校验，历史版本只列版本号与状态。"""
    _access(db, principal, project_id)
    character = creation_service.get_character_or_404(db, character_id)
    current = visual_baseline.latest_baseline(db, character.id)
    history = [
        {
            "id": str(row.id),
            "baseline_version": row.baseline_version,
            "status": row.status,
            "checksum": row.checksum,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in visual_baseline.list_baselines(db, character.id)
    ]
    return envelope(
        {
            "character_id": str(character.id),
            "character_name": character.name,
            "current": (
                visual_baseline.serialize_baseline(db, current, with_links=True)
                if current is not None
                else None
            ),
            "history": history,
        }
    )


@router.post("/projects/{project_id}/characters/{character_id}/visual-baseline/apply")
def apply_visual_baseline(
    project_id: UUID,
    character_id: UUID,
    payload: CharacterBaselineApply,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """把当前基线挂到集并立刻校验：不给集号即覆盖全剧，重复挂载不新建引用。"""
    project = _access(db, principal, project_id, need="creation.write")
    character = creation_service.get_character_or_404(db, character_id)
    baseline = visual_baseline.latest_baseline(db, character.id)
    if baseline is None:
        raise ValidationError("角色还没有视觉基线，先定基线再挂集", code="baseline_missing")
    links = visual_baseline.apply_baseline(
        db, project=project, baseline=baseline, episodes=payload.episodes
    )
    check = visual_baseline.check_baseline(db, baseline, links=links)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="character.baseline.applied",
        resource_type="character",
        resource_id=str(character_id),
        request_id=_request_id(request),
        details={
            "baseline_version": baseline.baseline_version,
            "episodes": [link.episode_number for link in links],
            "deviated": check["deviated"],
        },
    )
    db.commit()
    return envelope(
        {
            "baseline": visual_baseline.serialize_baseline(db, baseline, with_links=True),
            "check": check,
        }
    )


@router.get("/storyboards/{storyboard_id}/diff")
def diff_storyboard_version(
    storyboard_id: UUID,
    base: UUID = Query(...),
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """对比同集两个计划版本，返回镜头与契约的增删改。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="project.read",
    )
    _access(db, principal, creation_service.project_of_storyboard(db, base), need="project.read")
    return envelope(
        creation_service.diff_storyboard_versions(
            db, storyboard_id=storyboard_id, base_id=base
        )
    )


@router.post("/storyboards/{storyboard_id}/versions", status_code=201)
def create_storyboard_version(
    storyboard_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("production.write")),
    db: Session = Depends(get_db),
) -> dict:
    """以已固化版本为底派生下一版：只复制镜头与最新契约，不复制生成任务。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="production.write",
    )
    clone = creation_service.clone_storyboard_version(
        db, storyboard_id=storyboard_id, actor_user_id=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="storyboard.version_created",
        resource_type="storyboard",
        resource_id=str(clone.id),
        request_id=_request_id(request),
        details={"source": str(storyboard_id), "version": clone.version_number},
    )
    db.commit()
    shots = creation_service.list_shots(db, clone.id)
    return envelope(
        {
            "id": str(clone.id),
            "source_id": str(storyboard_id),
            "version": f"v{clone.version_number}",
            "shots": len(shots),
            "contracted": len(creation_repo.latest_contracts_by_shot(db, [s.id for s in shots])),
            "status": "编排中",
        }
    )


@router.post("/storyboards/{storyboard_id}/contracts/backfill")
def backfill_shot_contracts(
    storyboard_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("production.write")),
    db: Session = Depends(get_db),
) -> dict:
    """给缺契约的镜头批量补草稿，优先沿用同集上一版同镜头号的契约载荷。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="production.write",
    )
    result = creation_service.backfill_shot_contracts(
        db, storyboard_id=storyboard_id, actor_user_id=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="storyboard.contracts_backfilled",
        resource_type="storyboard",
        resource_id=str(storyboard_id),
        request_id=_request_id(request),
        details={
            "created": result["created"],
            "from_previous": result["from_previous"],
            "drafted": result["drafted"],
        },
    )
    db.commit()
    remaining = "、".join(str(number) for number in result["remaining"][:8]) or "—"
    return envelope(
        {
            "id": str(storyboard_id),
            "created": result["created"],
            "from_previous": result["from_previous"],
            "drafted": result["drafted"],
            "remaining": remaining,
        }
    )


@router.post("/storyboards/{storyboard_id}/unfreeze-requests", status_code=201)
def request_storyboard_unfreeze(
    storyboard_id: UUID,
    payload: UnfreezeRequestCreate,
    request: Request,
    principal: Principal = Depends(require_permission("production.write")),
    db: Session = Depends(get_db),
) -> dict:
    """对已固化版本提出解冻申请：留理由，等有管理权限的人审批。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="production.write",
    )
    record = creation_service.request_storyboard_unfreeze(
        db,
        storyboard_id=storyboard_id,
        reason=payload.reason,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="storyboard.unfreeze_requested",
        resource_type="storyboard",
        resource_id=str(storyboard_id),
        request_id=_request_id(request),
        details={"request": str(record.id), "reason": record.reason},
    )
    db.commit()
    return envelope(
        {
            "id": str(record.id),
            "storyboard_id": str(storyboard_id),
            "status": record.status,
            "reason": record.reason,
        }
    )


@router.post("/storyboard-unfreeze-requests/{request_id}/decision")
def decide_storyboard_unfreeze(
    request_id: UUID,
    payload: UnfreezeDecision,
    request: Request,
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    """审批解冻：通过则清空固化事件回到编排中，驳回保留固化。"""
    _access(
        db,
        principal,
        creation_service.project_of_unfreeze_request(db, request_id),
        need="project.manage",
    )
    record = creation_service.decide_storyboard_unfreeze(
        db,
        request_id=request_id,
        approve=payload.approve,
        note=payload.note,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="storyboard.unfreeze_decided",
        resource_type="storyboard",
        resource_id=str(record.storyboard_id),
        request_id=_request_id(request),
        details={"request": str(record.id), "status": record.status},
    )
    db.commit()
    return envelope(
        {
            "id": str(record.id),
            "storyboard_id": str(record.storyboard_id),
            "status": record.status,
        }
    )


@router.post("/storyboards/{storyboard_id}/freeze")
def freeze_storyboard(
    storyboard_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("production.write")),
    db: Session = Depends(get_db),
) -> dict:
    """固化计划版本：镜头契约齐备才允许，固化时间与操作人落库并写审计。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="production.write",
    )
    storyboard = creation_service.freeze_storyboard(
        db, storyboard_id=storyboard_id, actor_user_id=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="storyboard.frozen",
        resource_type="storyboard",
        resource_id=str(storyboard.id),
        request_id=_request_id(request),
        details={"locked_at": storyboard.locked_at.isoformat() if storyboard.locked_at else None},
    )
    db.commit()
    return envelope(
        {
            "id": str(storyboard.id),
            "status": "已固化",
            "locked_at": storyboard.locked_at.isoformat() if storyboard.locked_at else None,
            "asset_baseline": dict(storyboard.asset_baseline or {}),
        }
    )


@router.get("/storyboards/{storyboard_id}/readiness")
def read_storyboard_readiness(
    storyboard_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """固化前预告：按集给出齐备度、逐镜缺失项与集内时长偏差，与固化准入同源。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="project.read",
    )
    storyboard = creation_service.get_storyboard_or_404(db, storyboard_id)
    report = readiness.build(db, storyboard)
    return envelope(
        report,
        {"ready": report["ready"], "blockers": len(report["blockers"])},
    )


@router.get("/storyboards/{storyboard_id}/readiness/export")
def export_storyboard_readiness(
    storyboard_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> Response:
    """齐备度清单导出：一镜一行，缺失项合并成一列，派活时直接分发。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="project.read",
    )
    storyboard = creation_service.get_storyboard_or_404(db, storyboard_id)
    report = readiness.build(db, storyboard)
    return Response(
        content=readiness.to_csv(report),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="plan-readiness-v{storyboard.version_number}.csv"'
            )
        },
    )


@router.get("/projects/{project_id}/storyboard-plans")
def list_project_storyboard_plans(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """镜头计划：按分镜版本列计划，固化以全量镜头契约齐备为准。"""
    _access(db, principal, project_id)
    rows = creation_service.list_project_storyboard_plans(db, project_id)
    return envelope(rows, {"total": len(rows)})


@router.get("/projects/{project_id}/locations")
def list_project_locations(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """场地页取数：场景档案加最新版本号，供导演世界页直接消费。"""
    _access(db, principal, project_id)
    rows = creation_service.list_project_locations(db, project_id)
    return envelope(rows, {"total": len(rows)})


@router.get("/projects/{project_id}/scenes")
def list_production_scenes(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id)
    return envelope(
        [
            AssetRead.model_validate(row).model_dump(mode="json")
            for row in creation_service.list_project_assets(db, "scene", project_id)
        ]
    )


@router.post("/projects/{project_id}/scenes", status_code=201)
def create_production_scene(
    project_id: UUID,
    payload: AssetCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    return _create_asset(db, principal, project_id, payload, "scene", request)


@router.patch("/scenes/{scene_id}")
def update_scene(
    scene_id: UUID,
    payload: AssetUpdate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    return _update_asset(db, principal, "scene", scene_id, payload, request)


@router.post("/scenes/{scene_id}/versions", status_code=201)
def create_scene_version(
    scene_id: UUID,
    payload: AssetVersionCreate,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    return _create_asset_version(db, principal, "scene", scene_id, payload)


@router.get("/projects/{project_id}/props")
def list_props(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, project_id)
    return envelope(creation_service.list_project_props(db, project_id))


@router.post("/projects/{project_id}/props", status_code=201)
def create_prop(
    project_id: UUID,
    payload: AssetCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    return _create_asset(db, principal, project_id, payload, "prop", request)


@router.patch("/props/{prop_id}")
def update_prop(
    prop_id: UUID,
    payload: AssetUpdate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    return _update_asset(db, principal, "prop", prop_id, payload, request)


@router.post("/props/{prop_id}/versions", status_code=201)
def create_prop_version(
    prop_id: UUID,
    payload: AssetVersionCreate,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    return _create_asset_version(db, principal, "prop", prop_id, payload)


def _update_asset(
    db: Session,
    principal: Principal,
    kind: str,
    asset_id: UUID,
    payload: AssetUpdate,
    request: Request,
) -> dict:
    asset = creation_service.get_asset_or_404(db, kind, asset_id)
    _access(db, principal, asset.project_id, need="creation.write")
    updated = creation_service.update_production_asset(
        db,
        kind=kind,
        asset_id=asset_id,
        name=payload.name,
        description=payload.description,
        prop_kind=payload.kind,
        prop_owner=payload.owner,
        prop_state=payload.state,
        scene_type=payload.scene_type,
        layout=payload.layout,
        lighting=payload.lighting,
        color_tone=payload.color_tone,
        props_note=payload.props_note,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action=f"{kind}.updated",
        resource_type=kind,
        resource_id=str(asset.id),
        request_id=_request_id(request),
    )
    db.commit()
    return envelope(AssetRead.model_validate(updated).model_dump(mode="json"))


def _create_asset(
    db: Session,
    principal: Principal,
    project_id: UUID,
    payload: AssetCreate,
    kind: str,
    request: Request,
) -> dict:
    _access(db, principal, project_id, need="creation.write")
    asset = creation_service.create_production_asset(
        db,
        kind=kind,
        project_id=project_id,
        name=payload.name,
        description=payload.description,
        prop_kind=payload.kind,
        prop_owner=payload.owner,
        prop_state=payload.state,
        scene_type=payload.scene_type,
        layout=payload.layout,
        lighting=payload.lighting,
        color_tone=payload.color_tone,
        props_note=payload.props_note,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action=f"{kind}.created",
        resource_type=kind,
        resource_id=str(asset.id),
        request_id=_request_id(request),
    )
    db.commit()
    return envelope(AssetRead.model_validate(asset).model_dump(mode="json"))


def _create_asset_version(
    db: Session,
    principal: Principal,
    kind: str,
    asset_id: UUID,
    payload: AssetVersionCreate,
) -> dict:
    asset = creation_service.get_asset_or_404(db, kind, asset_id)
    _access(db, principal, asset.project_id, need="creation.write")
    version = creation_service.create_production_asset_version(
        db,
        kind=kind,
        asset_id=asset_id,
        appearance=payload.appearance,
        prompt=payload.prompt,
        reference_storage_key=payload.reference_storage_key,
    )
    db.commit()
    return envelope(AssetVersionRead.model_validate(version).model_dump(mode="json"))


# --- storyboards, shots, shot contracts ---------------------------------------


@router.post("/episodes/{episode_id}/storyboards", status_code=201)
def create_storyboard(
    episode_id: UUID,
    payload: StoryboardCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(
        db, principal, creation_service.project_of_episode(db, episode_id), need="creation.write"
    )
    storyboard = creation_service.create_storyboard(
        db, episode_id=episode_id, version_number=payload.version_number
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="storyboard.created",
        resource_type="storyboard",
        resource_id=str(storyboard.id),
        request_id=_request_id(request),
        details={"version_number": storyboard.version_number},
    )
    db.commit()
    return envelope(StoryboardRead.model_validate(storyboard).model_dump(mode="json"))


@router.get("/storyboards/{storyboard_id}/shots")
def list_shots(
    storyboard_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, creation_service.project_of_storyboard(db, storyboard_id))
    rows = creation_service.list_shots(db, storyboard_id)
    return envelope([ShotRead.model_validate(row).model_dump(mode="json") for row in rows])


@router.post("/storyboards/{storyboard_id}/shots", status_code=201)
def create_shot(
    storyboard_id: UUID,
    payload: ShotCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="creation.write",
    )
    shot = creation_service.create_shot(
        db,
        storyboard_id=storyboard_id,
        shot_number=payload.shot_number,
        scene_id=payload.scene_id,
        shot_size=payload.shot_size,
        description=payload.description,
        duration_seconds=payload.duration_seconds,
        camera_angle=payload.camera_angle,
        camera_move=payload.camera_move,
        prompt=payload.prompt,
        vfx_note=payload.vfx_note,
        ambience_note=payload.ambience_note,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="shot.created",
        resource_type="shot",
        resource_id=str(shot.id),
        request_id=_request_id(request),
        details={"shot_number": shot.shot_number},
    )
    db.commit()
    return envelope(ShotRead.model_validate(shot).model_dump(mode="json"))


@router.patch("/storyboards/{storyboard_id}/shots/grammar")
def update_shot_grammar(
    storyboard_id: UUID,
    payload: ShotGrammarBatch,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """批量维护镜头语法字段：一次提交多条镜头，固化后的版本整批拒绝。"""
    _access(
        db,
        principal,
        creation_service.project_of_storyboard(db, storyboard_id),
        need="creation.write",
    )
    result = creation_service.bulk_update_shot_grammar(
        db,
        storyboard_id=storyboard_id,
        patches=[patch.model_dump() for patch in payload.shots],
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="shot.grammar_updated",
        resource_type="storyboard",
        resource_id=str(storyboard_id),
        request_id=_request_id(request),
        details={"updated": result["updated"], "changed": result["changed"]},
    )
    db.commit()
    return envelope(
        {
            "shots": [
                ShotRead.model_validate(shot).model_dump(mode="json")
                for shot in result["shots"]
            ],
            "updated": result["updated"],
            "changed": result["changed"],
        }
    )


@router.get("/shots/{shot_id}/contracts")
def list_shot_contracts(
    shot_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, creation_service.project_of_shot(db, shot_id))
    rows = creation_service.list_shot_contracts(db, shot_id)
    return envelope([ShotContractRead.model_validate(row).model_dump(mode="json") for row in rows])


@router.post("/shots/{shot_id}/contracts", status_code=201)
def create_shot_contract(
    shot_id: UUID,
    payload: ShotContractCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, creation_service.project_of_shot(db, shot_id), need="creation.write")
    contract = creation_service.create_shot_contract(
        db, shot_id=shot_id, payload=payload.payload, created_by=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="shot.contract_created",
        resource_type="shot_contract",
        resource_id=str(contract.id),
        request_id=_request_id(request),
        details={"shot_id": str(shot_id), "version_number": contract.version_number},
    )
    db.commit()
    return envelope(ShotContractRead.model_validate(contract).model_dump(mode="json"))


@router.get("/shots/{shot_id}/candidates")
def list_shot_candidates(
    shot_id: UUID,
    capability: str | None = Query(default=None, max_length=40),
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, creation_service.project_of_shot(db, shot_id), need="project.read")
    rows = creation_service.list_shot_candidates(db, shot_id, capability)
    return envelope(rows, {"total": len(rows)})


@router.post("/shots/{shot_id}/candidates/{task_id}/select")
def select_shot_candidate(
    shot_id: UUID,
    task_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _access(db, principal, creation_service.project_of_shot(db, shot_id), need="creation.write")
    candidate = creation_service.select_shot_candidate(
        db, shot_id, task_id, principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="shot.candidate_selected",
        resource_type="shot",
        resource_id=str(shot_id),
        request_id=_request_id(request),
        details={
            "task_id": str(task_id),
            "storage_key": candidate["storage_key"],
            "timeline": candidate.get("timeline", {}),
        },
    )
    db.commit()
    return envelope(candidate)
