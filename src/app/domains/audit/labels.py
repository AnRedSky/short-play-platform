"""审计动作的中文口径。

动作码是机器口径（`资源.动作`），直接铺到界面会让读者面对一串英文点号；
这里把它收敛成一句中文短语，界面只读中文，原码仍保留在回执里供排查。
未收录的动作不猜，明确写「未收录的操作」，避免把新动作误读成相近的旧动作。
"""

from __future__ import annotations

ACTION_LABELS: dict[str, str] = {
    "asset.download.sign": "素材下载签名",
    "audio_asset.created": "音频素材创建",
    "audio_asset.file_attached": "音频文件挂载",
    "audio_asset.rights_updated": "音频授权更新",
    "audio.generation.submitted": "音频生成提交",
    "character.baseline.applied": "角色基线挂到全剧",
    "character.baseline.created": "角色基线创建",
    "character.created": "角色创建",
    "character.deleted": "角色删除",
    "creative_brief.created": "创意简报创建",
    "creative_plan.generated": "创意方案生成",
    "creative_plan.selected": "创意方案选定",
    "department.created": "部门创建",
    "department.deactivated": "部门停用",
    "department.reactivated": "部门恢复",
    "department.updated": "部门更新",
    "episode.created": "分集创建",
    "episode.updated": "分集更新",
    "generation.batch_submitted": "批量生成提交",
    "generation.defaults_updated": "生成参数默认值更新",
    "generation.model_degraded": "生成任务模型降级",
    "generation.pilot_submitted": "试跑生成提交",
    "generation.provider_callback": "供应商回调",
    "generation.queue_dispatched": "队列派发",
    "generation.queue_recovered": "队列恢复",
    "generation.shot_overrides_updated": "镜头级生成参数更新",
    "generation.task_cancel_requested": "生成任务取消",
    "generation.task_enqueued": "生成任务入队",
    "generation.task_paused": "生成任务暂停",
    "generation.task_resumed": "生成任务恢复",
    "generation.task_retried": "生成任务重试",
    "identity.bootstrap": "身份初始化",
    "identity.login": "登录",
    "lip_sync.concluded": "口型校验结论",
    "lip_sync.submitted": "口型校验提交",
    "model.profile.created": "模型档案创建",
    "model.profile.updated": "模型档案更新",
    "model.provider.created": "供应商创建",
    "model.provider.models_synced": "供应商模型同步",
    "model.provider.quick_connected": "供应商快速接入",
    "model.provider.tested": "供应商连通测试",
    "model.provider.tested_all": "供应商全部测试",
    "model.provider.updated": "供应商更新",
    "model.provider.upstream_checked": "上游可用性检查",
    "model.route.auto_filled": "能力路由自动补齐",
    "model.route.updated": "能力路由更新",
    "notification.read": "通知已读",
    "notification.read_all": "通知全部已读",
    "ops.backup.trigger": "备份触发",
    "ops.storage.cleanup": "存储清理",
    "organization.member_offboarded": "员工离职移交",
    "organization.member_updated": "员工信息更新",
    "post.cover.generated": "封面生成",
    "post.delivery.freeze": "交付包冻结",
    "post.episode.manual_output": "成片手动上传",
    "post.episode.output": "成片产出",
    "post.episode.render": "成片渲染",
    "post.timeline.create": "时间线创建",
    "post.timeline.finecut": "精剪提交",
    "post.timeline.freeze": "时间线冻结",
    "post.timeline.rebuild": "时间线重建",
    "project.abnormal.marked": "项目标记异常",
    "project.budget.updated": "项目预算更新",
    "project.created": "项目创建",
    "project.deleted": "项目移入回收站",
    "project.purge_files_failed": "项目文件清理失败",
    "project.purged": "项目彻底删除",
    "project.restored": "项目恢复",
    "project.member_added": "项目成员添加",
    "project.member_removed": "项目成员移除",
    "project.member_role_changed": "项目成员角色变更",
    "project.owner_transferred": "项目负责人转移",
    "project.updated": "项目信息更新",
    "quality.rule.updated": "质检规则更新",
    "rights.record.created": "权利记录创建",
    "role.assigned": "角色授予",
    "role.created": "角色创建",
    "role.unassigned": "角色收回",
    "script.blank_created": "空白剧本创建",
    "script.blocks_saved": "剧本段落保存",
    "script.created": "剧本创建",
    "script.reviewed": "剧本审核",
    "script.version_created": "剧本版本创建",
    "shot.candidate_selected": "镜头候选选定",
    "shot.contract_created": "镜头契约创建",
    "shot.created": "镜头创建",
    "shot.grammar_updated": "镜头语言更新",
    "storage.upload_session.expire": "上传会话过期",
    "story_bible.version_created": "故事设定版本创建",
    "story.created": "故事创建",
    "storyboard.contracts_backfilled": "分镜契约回填",
    "storyboard.created": "分镜创建",
    "storyboard.frozen": "分镜冻结",
    "storyboard.unfreeze_decided": "分镜解冻审批",
    "storyboard.unfreeze_requested": "分镜解冻申请",
    "storyboard.version_created": "分镜版本创建",
    "subtitle_line.updated": "字幕行更新",
    "subtitle_track.generated": "字幕轨生成",
    "subtitle_track.regenerated": "字幕轨重新生成",
    "subtitle_version.created": "字幕版本创建",
    "user.created": "员工账号创建",
    "user.welcome_notification_sent": "欢迎通知发送",
    "voice_profile.created": "声音档案创建",
    "voice_profile.rights_updated": "声音授权更新",
}

UNKNOWN_ACTION_LABEL = "未收录的操作"

# 对象与结果同样只把中文交给界面，原码留在回执里。
RESOURCE_LABELS: dict[str, str] = {
    "project": "项目",
    "user": "员工",
    "role": "角色",
    "notification": "通知",
    "department": "部门",
    "generation_task": "任务",
    "asset": "资产",
    "delivery": "交付",
}

RESULT_LABELS: dict[str, str] = {
    "success": "成功",
    "failure": "失败",
}

# 项目信息更新会按字段留痕；界面上的字段名也从这里取，避免露出字段键。
FIELD_LABELS: dict[str, str] = {
    "title": "项目名",
    "name": "名称",
    "summary": "简介",
    "genre": "类型",
    "audience": "受众",
    "episodes": "集数",
    "duration": "单集时长",
    "ratio": "画幅",
    "language": "语言",
    "style": "风格",
    "constraints": "限制条件",
    "budget": "预算",
    "department_id": "归属部门",
    "owner_user_id": "项目负责人",
    "status": "状态",
}

NO_DEPARTMENT = "未归属部门"
NO_OWNER = "未指定"

# 来源列说清「这条留痕从哪来」，请求编号留在回执里供排查，不上界面。
SRC_LABELS: dict[str, str] = {
    "api": "接口调用",
    "web": "页面操作",
    "system": "系统任务",
    "scheduler": "定时任务",
    "worker": "后台任务",
    "cli": "命令行",
}


def src_label(details: dict, request_id: str | None) -> str:
    raw = str(details.get("src") or "").strip()
    if raw:
        return SRC_LABELS.get(raw, raw)
    return "接口调用" if request_id else "系统"


def change_summary(details: dict) -> str:
    """把一条留痕的字段改动拼成一句可读的话；失败留痕给原因，没有内容就留空。"""
    items = details.get("changes")
    if not isinstance(items, list):
        reason = str(details.get("reason") or "").strip()
        if reason:
            return f"原因：{reason}"
        failed = details.get("failed")
        if isinstance(failed, list) and failed:
            names = "、".join(str(name) for name in failed[:5])
            more = "" if len(failed) <= 5 else f" 等 {len(failed)} 项"
            return f"未通过：{names}{more}"
        # 早期留痕只记了字段键与编号：至少说清改了哪个字段，并注明没有改前值。
        legacy = [key for key in details if key in FIELD_LABELS]
        if not legacy:
            return ""
        return "；".join(f"{FIELD_LABELS[key]}：已更新（旧记录未记改前值）" for key in legacy)
    parts: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or FIELD_LABELS.get(str(item.get("field")), "字段"))
        before = _readable(item.get("from"))
        after = _readable(item.get("to"))
        parts.append(f"{label}：{before} → {after}")
    return "；".join(parts)


def _readable(value: object) -> str:
    if value is None or value == "":
        return "空"
    return str(value)


def action_label(code: str | None) -> str:
    """动作码 → 中文短语；状态迁移这类动态码统一归到「项目状态变更」。"""
    text = (code or "").strip()
    if not text:
        return UNKNOWN_ACTION_LABEL
    if text.startswith("project.transition."):
        return "项目状态变更"
    return ACTION_LABELS.get(text, UNKNOWN_ACTION_LABEL)
