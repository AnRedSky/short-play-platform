"""按集批量提交生成任务（S7·VID-12）。

批量提交不是把单镜接口在循环里调一遍：一集几十个镜，若中途某个镜被门禁拦下，
页面需要知道「哪几镜成了、哪几镜没成、为什么」，而不是收到一个整体失败。
因此这里逐镜提交、逐镜留结论，失败原因沿用门禁给出的业务码与中文说明；
并发上限只截断本次提交数量，不改变已排队任务的优先级。
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.creation import repository as creation_repo
from app.domains.generation import repository as generation_repo
from app.domains.generation import service as generation_service
from app.domains.generation.constants import ACTIVE_TASK_STATUSES
from app.domains.projects.models import Project
from app.public.exceptions import AppError, not_found, validation_error

DEFAULT_MAX_CONCURRENCY = 4
MAX_MAX_CONCURRENCY = 20


def _shot_ids_of_episode(db: Session, project_id: UUID, episode_number: int) -> tuple[list, dict]:
    """本集当前分镜版本下的镜列表：没有分镜版本就明确报错，不静默返回空批。"""
    episode = creation_repo.get_episode_by_number(db, project_id, episode_number)
    if episode is None:
        raise not_found("该集不存在，请先创建分集")
    storyboard = creation_repo.latest_storyboard(db, episode.id)
    if storyboard is None:
        raise not_found("该集还没有分镜版本，请先在分镜阶段建立计划")
    shots = creation_repo.list_shots(db, storyboard.id)
    brief = {
        "id": str(storyboard.id),
        "version": f"v{storyboard.version_number}",
        "locked": storyboard.locked_at is not None,
    }
    return shots, brief


def _task_seq(db: Session, shot_id: UUID) -> int:
    """同镜第几次提交：幂等键带上序号，重提才不会被旧键命中。"""
    return generation_repo.count_tasks_for_shot(db, shot_id) + 1


def submit_episode_batch(
    db: Session,
    *,
    project: Project,
    episode_number: int,
    capability,
    prompt_template: str,
    parameters: dict,
    provider_code: str,
    model_code: str,
    max_attempts: int,
    max_concurrency: int,
    shot_ids: list[UUID] | None,
    retry_failed: bool,
    requested_by: UUID | None,
) -> dict:
    limit = max(1, min(max_concurrency or DEFAULT_MAX_CONCURRENCY, MAX_MAX_CONCURRENCY))
    shots, storyboard = _shot_ids_of_episode(db, project.id, episode_number)
    if shot_ids is not None:
        wanted = set(shot_ids)
        unknown = wanted - {shot.id for shot in shots}
        if unknown:
            raise validation_error(
                "指定的镜头不在本集当前分镜版本内",
                {"shot_ids": [str(item) for item in sorted(unknown, key=str)]},
            )
        shots = [shot for shot in shots if shot.id in wanted]
    if not shots:
        raise validation_error("本集没有可提交的镜头")

    # 在途任务先占额度：一集里已排队的镜不该被再来一批重复塞进队列。
    # 小样试跑不算在职：它只是同一镜的短样片，跑完仍要正式出一版，挡在这里会让整集提交不动。
    inflight = 0
    for shot in shots:
        active = generation_repo.active_task_for_shot(
            db, shot.id, ACTIVE_TASK_STATUSES, include_pilot=False
        )
        if active is not None:
            inflight += 1
    remaining = max(0, limit - inflight)

    items: list[dict] = []
    created = existing = retried = failed = skipped = 0
    for shot in shots:
        latest = generation_repo.latest_task_for_shot(db, shot.id, include_pilot=False)
        base = {
            "shot_id": str(shot.id),
            "shot_number": shot.shot_number,
            "shot_status": shot.status,
        }
        if latest is not None and latest.status in ACTIVE_TASK_STATUSES:
            existing += 1
            items.append(
                {
                    **base,
                    "status": "existing",
                    "task_id": str(latest.id),
                    "task_status": latest.status,
                    "code": "",
                    "message": "该镜已有在途任务，本次不重复提交",
                }
            )
            continue
        if remaining <= 0:
            skipped += 1
            items.append(
                {
                    **base,
                    "status": "skipped",
                    "task_id": str(latest.id) if latest is not None else "",
                    "task_status": latest.status if latest is not None else "",
                    "code": "BATCH_CONCURRENCY_LIMIT",
                    "message": f"超出本集并发上限（{limit}），下一批再提交",
                }
            )
            continue
        if retry_failed and latest is not None and latest.status == "failed":
            try:
                task = generation_service.retry_task(db, latest)
            except AppError as exc:
                failed += 1
                items.append(
                    {
                        **base,
                        "status": "failed",
                        "task_id": str(latest.id),
                        "task_status": latest.status,
                        "code": str(exc.code),
                        "message": exc.message,
                    }
                )
                continue
            retried += 1
            remaining -= 1
            items.append(
                {
                    **base,
                    "status": "retried",
                    "task_id": str(task.id),
                    "task_status": task.status,
                    "code": "",
                    "message": "已按失败原因重新提交",
                }
            )
            continue
        prompt = prompt_template or shot.prompt or shot.description or ""
        payload_parameters = dict(parameters or {})
        payload_parameters.setdefault("episode_number", episode_number)
        try:
            task, was_created = generation_service.create_task(
                db,
                project_id=project.id,
                capability=capability,
                prompt=prompt,
                parameters=payload_parameters,
                model_code=model_code,
                provider_code=provider_code,
                # 幂等键按「集—镜—分镜版本—第几次提交」生成：重提会得到新任务，
                # 同一批重复点击仍落到同一组任务上。
                idempotency_key=(
                    f"batch:{episode_number}:{shot.id}:"
                    f"{storyboard['version']}:{_task_seq(db, shot.id)}"
                ),
                requested_by=requested_by,
                shot_id=shot.id,
                max_attempts=max_attempts,
            )
        except AppError as exc:
            failed += 1
            items.append(
                {
                    **base,
                    "status": "failed",
                    "task_id": "",
                    "task_status": "",
                    "code": str(exc.code),
                    "message": exc.message,
                }
            )
            continue
        if was_created:
            created += 1
            remaining -= 1
        else:
            existing += 1
        items.append(
            {
                **base,
                "status": "created" if was_created else "existing",
                "task_id": str(task.id),
                "task_status": task.status,
                "code": "",
                "message": "已提交" if was_created else "同一批已提交过，沿用原任务",
            }
        )

    failures = [item for item in items if item["status"] == "failed"]
    return {
        "project_id": str(project.id),
        "episode_number": episode_number,
        "storyboard": storyboard,
        "requested": len(shots),
        "created": created,
        "existing": existing,
        "retried": retried,
        "failed": failed,
        "skipped": skipped,
        "concurrency": {"limit": limit, "inflight": inflight, "used": created + retried},
        "items": items,
        "failures": failures,
        "summary": _summary_text(
            len(shots),
            created=created,
            existing=existing,
            retried=retried,
            failed=failed,
            skipped=skipped,
        ),
    }


def _summary_text(
    total: int, *, created: int, existing: int, retried: int, failed: int, skipped: int
) -> str:
    parts = [f"本集 {total} 镜"]
    if created:
        parts.append(f"新提交 {created}")
    if retried:
        parts.append(f"重提 {retried}")
    if existing:
        parts.append(f"已在途 {existing}")
    if skipped:
        parts.append(f"超出并发上限 {skipped}")
    if failed:
        parts.append(f"未通过 {failed}")
    return "，".join(parts)
