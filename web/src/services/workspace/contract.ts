import type { Row } from '../types.ts'
import { toProjectRow, type ProjectDto } from '../projects/contract'

/**
 * 首页聚合的真实后端投影。
 *
 * 后端按能力码与状态码描述任务，页面按「任务类型 / 分集 / 中文状态」消费；
 * 项目条目与项目列表共用同一份行映射，避免两套口径。
 */
const CAPABILITY_TEXT: Record<string, string> = {
  text_to_video: '文生视频',
  image_to_video: '图生视频',
  text_to_image: '文生图',
  image_edit: '图像编辑',
  speech_synthesis: '语音合成',
  speech_recognition: '语音识别',
  video_upscale: '视频超清',
  video_edit: '视频编辑',
  music_generation: '音乐生成',
  lip_sync: '口型对齐',
  vision_understanding: '视觉理解',
  content_safety: '内容审核',
}

const TASK_STATUS_TEXT: Record<string, string> = {
  pending: '待派发',
  queued: '排队中',
  running: '执行中',
  retry_wait: '等待重试',
  paused: '已暂停',
  cancel_requested: '取消中',
}

/** 任务行：演示行自带中文类型与集数，保留原值；真实行按能力码与集号投影。 */
export function toHomeTaskRow(raw: Row): Row {
  const capability = String(raw.capability ?? '')
  // 集号先归一到数值再兜底：写成 Number(...) ?? 0 时 nullish 判断永远不成立，
  // 缺集号的行会显示成 NaN 而不是「—」。
  const episode = Number(raw.ep ?? raw.episode_number ?? 0) || 0
  return {
    ...raw,
    id: String(raw.id ?? ''),
    kind: CAPABILITY_TEXT[capability] ?? String(raw.kind ?? capability ?? '生成任务'),
    project: String(raw.project ?? raw.project_code ?? raw.project_id ?? ''),
    ep: episode === 0 ? '—' : episode,
    status: TASK_STATUS_TEXT[String(raw.status ?? '')] ?? String(raw.status ?? ''),
  }
}

/** 首页聚合：指标与通知直接透传，项目与任务按各自口径投影。 */
export function toHomeSummary(dto: Record<string, unknown>): Row {
  const summary: Row = { ...dto }
  if (Array.isArray(summary.projects)) {
    summary.projects = (summary.projects as Row[]).map((row) => toProjectRow(row as ProjectDto))
  }
  if (Array.isArray(summary.tasks)) {
    summary.tasks = (summary.tasks as Row[]).map(toHomeTaskRow)
  }
  return summary
}
