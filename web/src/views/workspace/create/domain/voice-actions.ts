import type { Row } from '../../../../services/types.ts'

/** 合成任务状态的中文说法：页面只认后端状态，不自行推断进度。 */
const STATUS_TEXT: Record<string, string> = {
  pending: '待派发',
  queued: '排队中',
  running: '合成中',
  retry_wait: '等待重试',
  succeeded: '已完成',
  failed: '已失败',
  cancelled: '已取消',
  cancel_requested: '正在取消',
  paused: '已暂停',
}

/** 对白行是否已可试听：只有合成产物已回写音频台账才放行。 */
export function canAudition(row: Row): boolean {
  return Boolean(row.auditionAssetId)
}

/** 重配的前提：台词非空，且该角色有可用音色（授权到期不放行）。 */
export function canResynthesize(row: Row): boolean {
  const profile = row.profile as Row | undefined
  if (!String(row.text ?? '').trim()) return false
  if (!profile) return false
  return profile.blocked !== true
}

function taskOf(row: Row): Row | undefined {
  return row.task as Row | undefined
}

/** 试听按钮旁的一句说明：说清为什么不可用，而不是把按钮灰着不讲理由。 */
export function auditionHint(row: Row): string {
  const task = taskOf(row)
  if (canAudition(row)) return '可试听：合成产物已入音频台账'
  if (task && String(task.status) === 'failed') {
    return `上次合成失败：${task.error || '后端未给出原因'}`
  }
  if (!row.profile) return '该角色还没有启用的音色档案'
  if ((row.profile as Row).blocked === true) return '音色授权已到期，先续期再重配'
  if (task) return '合成尚未出片，稍后再试或重新提交'
  return '尚未合成，先重配生成'
}

/** 最近一次合成的状态文案。 */
export function synthStatusText(row: Row): string {
  const task = taskOf(row)
  if (!task) return '未合成'
  const status = String(task.status ?? '')
  const text = STATUS_TEXT[status] ?? status
  if (status === 'failed') return `合成失败：${task.error || '后端未给出原因'}`
  return text
}

/** 字幕轨提示：过期如实标出，并且给出「以哪一版为准」的当前口径。 */
export function subtitleNotice(subtitle: Row | null | undefined): string {
  if (!subtitle) return '本集还没有字幕版本：对白配音完成后会按台词自动落一版草稿，再回到这里逐句校对'
  if (subtitle.stale === true) {
    const reason = subtitle.stale_reason ?? subtitle.staleReason
    return String(reason || '台词已更新，当前字幕需要重新生成')
  }
  const source = subtitle.source_script_version_number ?? subtitle.sourceVersion
  const base = `字幕 ${subtitle.version ?? ''} 与台词同版（第 ${source ?? '?'} 版）`
  // 配音完成会自动落一版草稿，这里把「待校对」说清楚，避免被当成已定稿。
  if (String(subtitle.status ?? '') === '待校对') {
    return `${base} · 待校对（配音完成后自动生成）`
  }
  return base
}

/** 差异清单的一句话结论：先给结论，再给四类计数。 */
export function diffSummaryText(diff: Row | null | undefined): string {
  if (!diff) return '尚未比对'
  const summary = (diff.summary ?? {}) as Row
  const changed = Number(diff.changed ?? 0)
  if (!changed) return '与当前台词逐句一致，无需重新生成'
  return `新增 ${Number(summary['新增'] ?? 0)} 句 · 删除 ${Number(summary['删除'] ?? 0)} 句 · 改写 ${Number(summary['改写'] ?? 0)} 句`
}

/** 差异项的展示语气：新增走成功色，删除走危险色，改写走提醒色，一致不强调。 */
export function diffTone(kind: unknown): string {
  const value = String(kind ?? '')
  if (value === '新增') return 'added'
  if (value === '删除') return 'removed'
  if (value === '改写') return 'changed'
  return 'same'
}

/** 逐句校对的可保存条件：文本非空、时间轴不倒挂，且确实改过。 */
export function canSaveLine(
  line: Row,
  draft: { text: string; startMs: number; endMs: number },
): boolean {
  const text = String(draft.text ?? '').trim()
  if (!text) return false
  if (draft.endMs && draft.endMs < draft.startMs) return false
  return (
    text !== String(line.text ?? '').trim() ||
    draft.startMs !== Number(line.startMs ?? 0) ||
    draft.endMs !== Number(line.endMs ?? 0)
  )
}
