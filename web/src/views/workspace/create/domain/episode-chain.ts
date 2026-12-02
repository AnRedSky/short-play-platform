import type { Row } from '../../../../services/types.ts'
import { EPISODE_STEP_ORDER, EPISODE_STATE_ORDER } from '../../../../composables/episodeState'

/** 七步的中文名：后端下发时用它，未下发时按固定顺序兜底。 */
const STEP_NAMES: Record<string, string> = {
  script: '剧本',
  storyboard: '分镜',
  asset: '素材',
  cut: '剪辑',
  voice: '声音',
  qc: '质检',
  output: '出片',
}

export interface ChainStep {
  key: string
  name: string
  index: number
  done: boolean
  current: boolean
}

/**
 * 单集执行链：以后端派生的步骤表为唯一依据，缺步骤表时按状态估算并明确标出。
 */
export function chainSteps(row: Row | undefined): ChainStep[] {
  const raw = (row?.steps ?? []) as Row[]
  const byKey = new Map(raw.map((step) => [String(step.key ?? ''), step]))
  const steps = EPISODE_STEP_ORDER.map((key, index) => {
    const step = byKey.get(key)
    return {
      key,
      name: String(step?.name ?? STEP_NAMES[key] ?? key),
      index,
      done: Boolean(step?.done),
      current: false,
    }
  })
  const firstOpen = steps.find((step) => !step.done)
  if (!firstOpen) return steps
  firstOpen.current = true
  return steps
}

/** 当前集是否由后端给出真实步骤表：没有时页面只能按状态估算，必须如实标注。 */
export function chainEstimated(row: Row | undefined): boolean {
  const steps = (row?.steps ?? []) as Row[]
  return steps.length === 0
}

/** 估算口径：只按集状态给一个七步里的位置，不是真实步骤判定。 */
export function estimatedSteps(row: Row | undefined): ChainStep[] {
  const status = String(row?.status ?? '未开始')
  const doneUntil = status === '已完成' ? 7 : status === '待成片' ? 4 : status === '进行中' ? 1 : 0
  return EPISODE_STEP_ORDER.map((key, index) => ({
    key,
    name: STEP_NAMES[key],
    index,
    done: index < doneUntil,
    current: index === doneUntil,
  }))
}

/** 页面统一取链：后端有步骤表就用后端，没有才退回估算。 */
export function episodeChain(row: Row | undefined): { steps: ChainStep[]; estimated: boolean } {
  if (!row) return { steps: estimatedSteps(undefined), estimated: true }
  const steps = chainSteps(row)
  const estimated = chainEstimated(row)
  return { steps: estimated ? estimatedSteps(row) : steps, estimated }
}

/** 一句话说明：完成几步、卡在哪一步、是否与项目段自洽。 */
export function chainSummary(row: Row | undefined): string {
  if (!row) return '暂无集状态'
  const total = Number(row.totalSteps ?? EPISODE_STEP_ORDER.length)
  const done = Number(row.doneSteps ?? 0)
  const status = String(row.status ?? '未开始')
  if (status === '已完成') return `七步已完成（${done} / ${total}），成片已登记`
  const stepName = String(row.stepName ?? STEP_NAMES[String(row.step ?? '')] ?? '剧本')
  return `已完成 ${done} / ${total} 步，当前在「${stepName}」· ${status}`
}

/** 阻断原因：后端给几条列几条；标了已阻塞却没给原因的，如实说「原因未给出」。 */
export function chainBlockers(row: Row | undefined): string[] {
  const blocks = ((row?.blocks ?? []) as unknown[]).map((item) => String(item ?? '')).filter(Boolean)
  if (blocks.length) return blocks
  if (String(row?.status ?? '') === '已阻塞') return ['集状态为已阻塞，但后端没有给出原因']
  return []
}

/** 进度条宽度：只用于展示，不参与任何判定。 */
export function chainPercent(row: Row | undefined): number {
  const total = Number(row?.totalSteps ?? EPISODE_STEP_ORDER.length) || EPISODE_STEP_ORDER.length
  const done = Number(row?.doneSteps ?? 0)
  return Math.max(0, Math.min(100, Math.round((done / total) * 100)))
}

/** 全剧概览：按后端给定的五档顺序统计，没有任务的档位也保留零值。 */
export function episodeOverview(rows: Row[]): { status: string; count: number }[] {
  const counts = new Map<string, number>(EPISODE_STATE_ORDER.map((state) => [state, 0]))
  for (const row of rows) {
    const status = String(row.status ?? '未开始')
    counts.set(status, (counts.get(status) ?? 0) + 1)
  }
  return [...counts.entries()].map(([status, count]) => ({ status, count }))
}
