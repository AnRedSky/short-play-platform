import type { Row } from '../services/types.ts'

/** 集状态五档：由后端按真实对象派生，前端只负责呈现顺序与文案。 */
export const EPISODE_STATE_ORDER = ['未开始', '进行中', '待成片', '已完成', '已阻塞'] as const

/** 集内七步固定顺序：与后端 EPISODE_STEPS 一致，缺字段时按此补齐展示。 */
export const EPISODE_STEP_ORDER = ['script', 'storyboard', 'asset', 'cut', 'voice', 'qc', 'output'] as const

/** 某一步是否完成：只读后端派生的步骤表，不在前端另算一套。 */
export function stepDone(row: Row | undefined, key: string): boolean {
  const steps = (row?.steps ?? []) as Row[]
  return Boolean(steps.find((step) => step.key === key)?.done)
}

/** 集状态一句话：集次、状态、七步进度与前一个未完成步骤。 */
export function episodeStateText(row: Row | undefined): string {
  if (!row) return '暂无集状态'
  const no = Number(row.no ?? 0)
  const status = String(row.status ?? '未开始')
  const progress = String(row.progress ?? '0 / 7')
  const stepName = String(row.stepName ?? '')
  const tail = status === '已完成' ? '七步已全部完成' : `下一步：${stepName || '剧本'}`
  return `第 ${no} 集 · ${status} · ${progress} · ${tail}`
}

/** 状态配色：完成走成功色，阻塞走危险色，其余按进行中与等待区分。 */
export function episodeStateTone(status: unknown): string {
  const value = String(status ?? '')
  if (value === '已完成') return 'done'
  if (value === '已阻塞') return 'danger'
  if (value === '待成片') return 'waiting'
  if (value === '进行中') return 'active'
  return 'muted'
}

/** 集状态分布：页面页头与报表共用的计数口径。 */
export function episodeStateCounts(rows: Row[]): Record<string, number> {
  const counts: Record<string, number> = {}
  for (const state of EPISODE_STATE_ORDER) counts[state] = 0
  for (const row of rows) {
    const status = String(row.status ?? '未开始')
    counts[status] = (counts[status] ?? 0) + 1
  }
  return counts
}
