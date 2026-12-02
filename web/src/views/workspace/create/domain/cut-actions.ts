import type { Row } from '../../../../services/types.ts'

/** 时间线是否可重建：草稿与已冻结都允许重算索引，缺时间线时按钮不该出现。 */
export function canRebuild(timeline: Row | null | undefined): boolean {
  return Boolean(timeline && timeline.record_id)
}

/** 冻结只能在草稿态做，且不能带着失效片段或上游改动冻结。 */
export function canFreeze(timeline: Row | null | undefined, blockers: Row[]): boolean {
  if (!timeline) return false
  if (String(timeline.status ?? '') !== '编辑中') return false
  return blockers.length === 0
}

/** 冻结按钮旁的说明：把拦住的每一项都说出来，不只报一个总数。 */
export function freezeHint(timeline: Row | null | undefined, blockers: Row[]): string {
  if (!timeline) return '本集还没有时间线，先按镜头铺一版'
  if (String(timeline.status ?? '') !== '编辑中') return '本版已冻结，改动请新建版本'
  if (!blockers.length) return '可以冻结：出片前的一步'
  return blockers.map((row) => String(row.message ?? '')).filter(Boolean).join('；')
}

/** 标脏数只认后端：时间线自带的失效片段数与上游改动标记。 */
export function dirtyCount(timeline: Row | null | undefined): number {
  return Number(timeline?.stale ?? 0)
}

/** 上游是否在建版后改过：后端给标记，页面不自己比版本号。 */
export function sourceChanged(timeline: Row | null | undefined): boolean {
  return Boolean(timeline?.sourceStale)
}

/** 音频取源摘要：可用轨数与缺源片段数一眼可见。 */
export function mixSummary(audio: Row | null | undefined): string {
  const summary = (audio?.summary ?? {}) as Row
  if (!audio || !Number(summary.tracks ?? 0)) return '本集时间线还没有音频轨'
  const parts = [
    `音频轨 ${summary.tracks} 条，可用 ${summary.availableTracks ?? 0} 条`,
    `片段 ${summary.items ?? 0} 个，就绪 ${summary.ready ?? 0} 个`,
  ]
  if (Number(summary.blocked ?? 0)) parts.push(`缺源或授权无效 ${summary.blocked} 个`)
  if (Number(summary.unbound ?? 0)) parts.push(`未绑定 ${summary.unbound} 个`)
  return parts.join('；')
}

/** 轨道行：视频轨之外，音频轨逐条给出真实可用性。 */
export function trackRows(audio: Row | null | undefined, videoStatus: string, clips: number): Row[] {
  const rows: Row[] = [
    { key: 'video', label: '视频轨', source: '分镜片段', count: clips, status: videoStatus },
  ]
  for (const track of ((audio?.tracks ?? []) as Row[])) {
    rows.push({
      key: String(track.kind ?? ''),
      label: String(track.name ?? ''),
      source: String(track.reason || '音频台账'),
      count: Number(track.itemCount ?? 0),
      status: String(track.state ?? ''),
    })
  }
  return rows
}
