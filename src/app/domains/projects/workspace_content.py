"""项目工作区内容：把浏览器里的那份内容存到云端。

背景：剧本工作台的故事方案、分集大纲与正文原先只写浏览器本地存储，换设备、换浏览器或清
缓存即全部丢失，后端只剩项目骨架。这里按项目保存整份内容快照，读写都走版本号：

- 读：没有记录时返回 ``content: null``，前端仍按本地内容启动，不因后端空而清空页面。
- 写：带 ``baseRevision`` 时做乐观并发；不带则直接覆盖（首次上传）。
- 冲突：版本不一致抛 ``WorkspaceConflict``，由路由层转 409，前端提示「云端有更新的版本」，
  不在这里做逐字段合并——两份内容都没有可靠的合并依据。
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.projects.models import Project, WorkspaceContent


class WorkspaceConflict(Exception):
    """云端版本比调用方读到的更新。"""

    def __init__(self, revision: int, updated_at: datetime | None) -> None:
        super().__init__("workspace content is newer on the server")
        self.revision = revision
        self.updated_at = updated_at


def get_content(db: Session, project_id: UUID) -> WorkspaceContent | None:
    return db.scalars(
        select(WorkspaceContent).where(WorkspaceContent.project_id == project_id)
    ).first()


def serialize(row: WorkspaceContent | None) -> dict:
    if row is None:
        return {
            "content": None,
            "revision": 0,
            "entry": "",
            "choice": "",
            "updatedAt": None,
            "updatedBy": None,
        }
    return {
        "content": row.payload or {},
        "revision": row.revision,
        "entry": row.entry,
        "choice": row.choice,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
        "updatedBy": str(row.updated_by) if row.updated_by else None,
    }


def save_content(
    db: Session,
    project: Project,
    *,
    payload: dict,
    entry: str,
    choice: str,
    base_revision: int | None,
    user_id: UUID | None,
) -> WorkspaceContent:
    """写入整份内容；版本号每写一次加一，供前端判断云端是否更新。"""
    row = get_content(db, project.id)
    if row is None:
        row = WorkspaceContent(
            project_id=project.id,
            payload=payload,
            entry=entry,
            choice=choice,
            revision=1,
            updated_by=user_id,
        )
        db.add(row)
        db.flush()
        return row

    # 只有调用方明确带了版本号才校验：首次上传（本地有内容、云端还没有）本来就没有基准。
    if base_revision is not None and base_revision != row.revision:
        raise WorkspaceConflict(row.revision, row.updated_at)

    row.payload = payload
    row.entry = entry
    row.choice = choice
    row.revision = row.revision + 1
    row.updated_by = user_id
    db.flush()
    return row
