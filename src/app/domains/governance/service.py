"""治理明细回执：只做字段投影与状态判定，不复制业务规则。"""

from decimal import Decimal

from app.domains.compliance.models import RightRecord
from app.domains.costs.constants import CAPABILITY_LABELS
from app.domains.generation.models import GenerationTask, TaskAttempt, UsageRecord
from app.domains.models.models import CapabilityRoute, ModelProfile
from app.domains.organizations.models import OffboardingRecord
from app.domains.projects.models import Project, ProjectMember
from app.domains.quality.models import QualityIssue, QualityReport
from app.domains.users.models import User

PROJECT_ROLE_LABELS = {
    "owner": "项目负责人",
    "producer": "制片",
    "writer": "编剧",
    "director": "导演",
    "editor": "剪辑",
    "viewer": "只读",
}


def _money(value: Decimal | float | None) -> str:
    return f"¥{float(value or 0):,.2f}"


def serialize_invocation(
    row: UsageRecord, attempt: TaskAttempt | None, task: GenerationTask | None
) -> dict:
    status = "失败" if row.failure else "成功"
    if row.failure and row.billing_status == "争议":
        status = "失败 · 争议"
    prompt = str((task.request_payload or {}).get("prompt") or "") if task is not None else ""
    return {
        "id": row.code or f"IV-{str(row.id)[:8]}",
        "task": str(row.task_id) if row.task_id else "—",
        "provider": row.provider_code,
        "model": row.model_code or "—",
        "vendorTask": (attempt.provider_task_id if attempt is not None else None) or "—",
        "cap": CAPABILITY_LABELS.get(row.capability, row.capability or "—"),
        "input": prompt[:60] or "—",
        "usage": f"{row.quantity} {row.unit}",
        "cost": _money(row.amount),
        "status": status,
        "at": row.created_at.isoformat() if row.created_at else "—",
    }


def serialize_risk_of_rights(row: RightRecord, project: Project | None) -> dict:
    return {
        "id": f"RK-{row.code}",
        "project": project.code if project is not None else "—",
        "type": "授权",
        "where": row.subject,
        "level": "高" if row.commercial == "可商用" else "中",
        "owner": row.owner,
        "status": "待处理",
        "note": f"授权已于 {row.expires_on.isoformat()} 到期" if row.expires_on else "",
        "source": "权利台账",
    }


def serialize_risk_of_issue(
    issue: QualityIssue, report: QualityReport, project: Project | None
) -> dict:
    return {
        "id": f"RK-{report.code}-{issue.rule_code}",
        "project": project.code if project is not None else "—",
        "type": "质检",
        "where": issue.location or report.object_label or "—",
        "level": "高" if issue.severity in ("高", "严重") else "中",
        "owner": "—",
        "status": issue.status,
        "note": issue.note or issue.action or "",
        "source": f"质检报告 {report.code}",
    }


def serialize_risk_of_budget(project: Project) -> dict:
    used = float(project.actual or 0)
    total = float(project.budget or 0)
    return {
        "id": f"RK-BUDGET-{project.code}",
        "project": project.code,
        "type": "预算",
        "where": f"已用 ¥{used:,.2f} / 预算 ¥{total:,.2f}",
        "level": "高",
        "owner": project.code,
        "status": "处理中",
        "note": "预算已用尽，新建任务会被阻断",
        "source": "项目预算",
    }


def serialize_capability(
    route: CapabilityRoute,
    primary: ModelProfile | None,
    backup: ModelProfile | None,
) -> dict:
    if primary is None:
        status = "未接入"
    elif primary.status == "启用":
        status = "已接入"
    else:
        status = f"主模型{primary.status}"
    parts = [f"主模型 {primary.model_id}" if primary is not None else "主模型未配置"]
    if backup is not None:
        parts.append(f"备用 {backup.model_id}")
    if route.fallback_strategy:
        parts.append(route.fallback_strategy)
    return {
        "item": CAPABILITY_LABELS.get(route.capability, route.capability),
        "capability": route.capability,
        "status": status,
        "note": " · ".join(parts),
        "version": route.version,
    }


def serialize_grant(member: ProjectMember, project: Project, user: User) -> dict:
    """项目授权按行读：要知道是谁、在哪个项目、什么角色、什么时候给的、人还在不在职。
    编号同时给出，是因为改角色与回收都要用它拼项目成员接口，界面不该再回查一遍。
    """
    return {
        "id": f"{project.code}:{user.email}",
        "projectId": str(project.id),
        "project": project.code,
        "projectName": project.title,
        "userId": user.email,
        "userUuid": str(user.id),
        "userName": user.full_name,
        "roleCode": member.project_role,
        "role": PROJECT_ROLE_LABELS.get(member.project_role, member.project_role),
        "grantedAt": member.created_at.isoformat() if member.created_at else "—",
        "memberActive": bool(member.is_active),
        "userActive": bool(user.is_active),
    }


def serialize_handover(
    record: OffboardingRecord,
    user: User | None,
    handover: User | None = None,
    *,
    project_codes: dict[str, str] | None = None,
    role_names: dict[str, str] | None = None,
) -> dict:
    """离职台账只回真实发生过的事：项目、角色、授权、会话各自回收了多少。

    计数之外还要能说清「回收了哪几部作品、哪几个角色」，否则台账只能看数字，回溯不了具体范围。
    旧记录当时只写了项目编号，这里按编号还原成项目编码；角色编码缺失时如实留空，不猜。
    """
    details = record.details or {}
    owned = details.get("owned_projects") or []
    code_map = project_codes or {}
    if details.get("revoked_project_codes"):
        # 新记录直接存了项目编码，原样展示。
        revoked_projects = [str(item) for item in details["revoked_project_codes"]]
    else:
        revoked_projects = []
        for raw in details.get("revoked_projects") or []:
            key = str(raw)
            # 旧记录只存了编号：还原不出来就写「未登记编号」，不把一串编号当项目名展示。
            revoked_projects.append(code_map.get(key, "未登记编号"))
    revoked_roles = details.get("revoked_role_codes") or []
    name_map = role_names or {}
    role_labels = [name_map.get(code, code) for code in revoked_roles]
    # 旧记录只记了数量，没存编码：明说没留档，不能拿一个破折号冒充「什么都没收」。
    revoked_projects_text = (
        "、".join(revoked_projects)
        if revoked_projects
        else ("未留档项目编号" if record.project_authorizations_revoked else "—")
    )
    revoked_roles_text = (
        "、".join(role_labels)
        if role_labels
        else ("未留档角色编码" if record.roles_revoked else "—")
    )
    return {
        "id": str(record.id),
        "user": user.full_name if user is not None else "—",
        "email": user.email if user is not None else "—",
        "handoverTo": handover.full_name if handover is not None else "—",
        "handoverEmail": handover.email if handover is not None else "—",
        "projects": f"{record.transferred_project_count}/{record.project_count}",
        "transferredProjects": "、".join(owned) if owned else "—",
        "revokedProjects": revoked_projects_text,
        "revokedRoles": revoked_roles_text,
        "roles": record.roles_revoked,
        "grants": record.permission_grants_revoked,
        "projectGrants": record.project_authorizations_revoked,
        "sessions": record.sessions_revoked,
        "owned": "、".join(owned) if owned else "—",
        "status": "已闭环" if record.status == "completed" else record.status,
        "at": record.completed_at.isoformat() if record.completed_at else "—",
        "note": record.note,
    }
