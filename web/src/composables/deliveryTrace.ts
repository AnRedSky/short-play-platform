/** 追溯索引的呈现口径：一集六环，断在哪一环、上游漂没漂，都说清楚。 */
import type { Row } from '../services/types.ts'

export const TRACE_STEPS = ['成片', '时间线', '计划版本', '剧本版本', '质检报告', '终审'] as const

/** 一集追溯链的抬头：完整／缺哪几环／上游漂移，一句话给出，不埋在明细里。 */
export function traceHeadline(row: Row): string {
  const episode = Number(row.episode ?? 0)
  const title = String(row.title ?? '')
  const prefix = title ? `第 ${episode} 集 · ${title}` : `第 ${episode} 集`
  const missing = (row.missing ?? []) as string[]
  const drifted = (row.drifted ?? []) as string[]
  const parts: string[] = []
  if (row.complete === false) {
    parts.push(missing.length ? `断在${missing.join('、')}` : '追溯链不完整')
  } else {
    parts.push('六环齐全')
  }
  if (drifted.length) parts.push(`${drifted.join('、')}已变更`)
  return `${prefix}｜${parts.join('；')}`
}

/** 单环明细：环名、标识与说明拼成一行，标识为空时不留空括号。 */
export function traceStepText(step: Row): string {
  const name = String(step.step ?? '')
  const label = String(step.label ?? '')
  const detail = String(step.detail ?? '')
  const at = String(step.at ?? '')
  const head = label ? `${name} ${label}` : name
  const tail = [detail, at].filter(Boolean).join(' · ')
  return tail ? `${head}：${tail}` : head
}

/** 整包汇总：几集完整、哪些集断链，用于交付包抽屉与页面提示。 */
export function traceSummaryText(rows: Row[]): string {
  if (!rows.length) return '还没有成片，追溯链为空'
  const complete = rows.filter((row) => row.complete !== false).length
  const broken = rows.filter((row) => row.complete === false).map((row) => Number(row.episode ?? 0))
  const head = `${complete} / ${rows.length} 集追溯链完整`
  return broken.length ? `${head}；断链：第 ${broken.join('、')} 集` : `${head}，可逐集展开`
}
