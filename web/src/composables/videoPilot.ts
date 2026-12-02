/**
 * 视频阶段的小样试跑与批次包展示口径。
 *
 * 页面上只需要两件事：这条试跑到底跑没跑、跑成什么样；以及导出前告诉用户
 * 包里有什么。判定与文案都在这里收口，画布不自己拼句子。
 */
import type { Row } from '../services/types.ts'

export type PilotTone = 'ok' | 'warn' | 'bad' | 'idle'

export interface PilotRow {
  shot: string
  status: string
  text: string
  tone: PilotTone
}

export interface PilotView {
  verdict: 'empty' | 'pending' | 'ready' | 'blocked'
  text: string
  tone: PilotTone
  totals: string
  rows: PilotRow[]
}

const VERDICT_TONE: Record<string, PilotTone> = {
  empty: 'idle',
  pending: 'warn',
  ready: 'ok',
  blocked: 'bad',
}

const STATUS_TONE: Record<string, PilotTone> = {
  succeeded: 'ok',
  failed: 'bad',
  cancelled: 'bad',
  running: 'warn',
  queued: 'warn',
  pending: 'warn',
  retry_wait: 'warn',
  paused: 'warn',
}

const STATUS_TEXT: Record<string, string> = {
  succeeded: '已出片',
  failed: '失败',
  cancelled: '已取消',
  running: '生成中',
  queued: '排队中',
  pending: '待调度',
  retry_wait: '等待重试',
  paused: '已暂停',
}

export function pilotTone(status: string): PilotTone {
  return STATUS_TONE[status] ?? 'idle'
}

export function toPilotView(report: Row | null | undefined): PilotView {
  const verdict = String(report?.verdict ?? 'empty')
  const totals = (report?.totals ?? {}) as Row
  const items = (report?.items ?? []) as Row[]
  const rows: PilotRow[] = items.map((item) => {
    const shotNumber = Number(item.shot_number ?? 0)
    const status = String(item.status ?? '')
    const duration = Number(item.duration_seconds ?? 0)
    const source = Number(item.source_duration_seconds ?? 0)
    const resolution = String(item.resolution ?? '').trim()
    const reason = String(item.error_message ?? '').trim()
    const parts = [STATUS_TEXT[status] ?? status ?? '未知状态']
    if (duration > 0) parts.push(source > duration ? `${duration} 秒（原 ${source} 秒）` : `${duration} 秒`)
    if (resolution) parts.push(resolution)
    if (reason) parts.push(reason)
    return {
      shot: shotNumber > 0 ? `第 ${shotNumber} 镜` : '未记录镜号',
      status: STATUS_TEXT[status] ?? status,
      text: parts.join(' · '),
      tone: pilotTone(status),
    }
  })
  const totalText = [
    `${Number(totals.shots ?? 0)} 镜`,
    `成功 ${Number(totals.succeeded ?? 0)}`,
    `失败 ${Number(totals.failed ?? 0)}`,
  ]
  if (Number(totals.inflight ?? 0) > 0) totalText.push(`在跑 ${Number(totals.inflight ?? 0)}`)
  if (Number(totals.runs ?? 0) > Number(totals.shots ?? 0)) {
    totalText.push(`累计试跑 ${Number(totals.runs ?? 0)} 次`)
  }
  return {
    verdict: (['empty', 'pending', 'ready', 'blocked'].includes(verdict) ? verdict : 'empty') as PilotView['verdict'],
    text: String(report?.text ?? '本集还没有跑过小样，先挑少量镜头试跑再整集提交'),
    tone: VERDICT_TONE[verdict] ?? 'idle',
    totals: totalText.join(' · '),
    rows,
  }
}

/** 提交回执里的试跑档位：让用户知道这次到底压了多少。 */
export function pilotLimitsText(result: Row | null | undefined): string {
  const pilot = (result?.pilot ?? {}) as Row
  const shots = Number(pilot.shot_limit ?? 0)
  const duration = Number(pilot.duration_limit_seconds ?? 0)
  const scale = Number(pilot.resolution_scale ?? 0)
  if (!shots) return ''
  const parts = [`最多 ${shots} 镜`, `时长封顶 ${duration} 秒`]
  if (scale > 0) parts.push(`分辨率按 ${Math.round(scale * 100)}% 降档`)
  return parts.join(' · ')
}

/** 导出口径：包里有几镜、含不含试跑，一句话说清。 */
export function packageHintText(packageRow: Row | null | undefined): string {
  if (!packageRow) return ''
  const totals = (packageRow.totals ?? {}) as Row
  const parts = [
    `本包 ${Number(totals.shots ?? 0)} 镜`,
    `已提交 ${Number(totals.with_task ?? 0)}`,
    `产物 ${Number(totals.outputs ?? 0)} 件`,
  ]
  if (packageRow.include_pilot) parts.push(`含小样 ${Number(totals.pilot_rows ?? 0)} 镜`)
  return parts.join(' · ')
}
