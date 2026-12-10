/**
 * 任务列表的行口径。
 *
 * 生成任务的接口回的是库里原样：状态是 queued / running 这类英文码，能力是
 * video.generate 这类编码，尝试次数拆在 attempt_count 与 max_attempts 两个字段里。
 * 直接把这些铺到页面上，业务看到的是英文码；而重试与取消的门禁又按中文状态判断，
 * 结果失败任务永远重试不了。这里统一转成中文与可读文案，原文留在 raw_status 备查。
 */

import type { Row } from '../services/types.ts'
import { formatDateTime } from './formatDateTime'

/** 与后端 generation/constants.py 的 TASK_STATUSES 一一对应。 */
export const TASK_STATUS_LABELS: Record<string, string> = {
  pending: '待执行',
  queued: '排队中',
  running: '执行中',
  retry_wait: '等待重试',
  paused: '已暂停',
  succeeded: '成功',
  failed: '失败',
  cancel_requested: '取消申请中',
  cancelled: '已取消',
}

/** 与后端 analytics 的能力标签保持同一口径，避免两页两种叫法。 */
export const CAPABILITY_LABELS: Record<string, string> = {
  'video.generate': '视频生成',
  'video.edit': '视频编辑',
  'image.generate': '图像生成',
  'image.edit': '图像编辑',
  'audio.tts': '语音合成',
  'audio.asr': '语音识别',
  'quality.check': '质量检测',
  'media.render': '合成与转码',
}

export function taskStatusText(value: unknown): string {
  const code = String(value ?? '').trim()
  if (!code) return '—'
  return TASK_STATUS_LABELS[code] ?? code
}

export function capabilityText(value: unknown): string {
  const code = String(value ?? '').trim()
  if (!code) return '—'
  return CAPABILITY_LABELS[code] ?? code
}

/** 尝试次数后端拆成两列，摆在一起才对得上「第几次 / 最多几次」；时间按本地时区。 */
export function normalizeTaskRow(row: Row): Row {
  const rawStatus = String(row.status ?? '').trim()
  const attempt = Number(row.attempt_count ?? 0)
  const max = Number(row.max_attempts ?? 0)
  return {
    ...row,
    raw_status: rawStatus,
    status: taskStatusText(rawStatus),
    capability_label: capabilityText(row.capability),
    attempt_text: max > 0 ? `${attempt} / ${max}` : String(attempt),
    created_text: formatDateTime(row.created_at),
    // 重试门禁读的是 attempt / maxAttempts / failReason 三个旧键；后端给的是
    // attempt_count / max_attempts / error_message，不补别名就会把「已重试 3 次」算成 0。
    attempt,
    maxAttempts: max > 0 ? max : 3,
    failReason: String(row.error_message ?? ''),
    fallback_note: fallbackNote(row),
  }
}

/**
 * 降级留痕：主模型失败后换了哪个模型。
 *
 * 后端把切换事实记在请求体的 fallback_history 里（每次切换一条 from/to），
 * 这里只取最后一次切换，转成一句人能读懂的话；没降级过就返回空串。
 */
export function fallbackNote(row: Row): string {
  const payload = row.request_payload
  if (!payload || typeof payload !== 'object') return ''
  const history = (payload as Record<string, unknown>).fallback_history
  if (!Array.isArray(history) || !history.length) return ''
  const last = history[history.length - 1]
  if (!last || typeof last !== 'object') return ''
  const to = (last as Record<string, unknown>).to
  if (!to || typeof to !== 'object') return ''
  const model = String((to as Record<string, unknown>).model ?? '').trim()
  if (!model) return ''
  return `已降级至 ${model}`
}
