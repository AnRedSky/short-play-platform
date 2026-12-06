import type { Row } from '../services/types.ts'

export type StatementRow = {
  capability: string
  name: string
  unit: string
  entries: number
  quantity: number
  amount: string
  failed: string
  reconciliation: string
  unitNote: string
}

function money(value: unknown): string {
  const parsed = Number(value ?? 0)
  if (!Number.isFinite(parsed)) return '¥0'
  return `¥${parsed.toLocaleString('zh-CN', { maximumFractionDigits: 2 })}`
}

/** 账单逐能力行：数量带计费单位，失败单独成一列（失败调用不计费），口径异常单独写一句。 */
export function toStatementRows(groups?: Row[] | null): StatementRow[] {
  return (groups ?? [])
    .filter((group) => group && String(group.capability ?? '').trim())
    .map((group) => {
      const mismatch = Number(group.unit_mismatch_entries ?? 0)
      const recorded = Array.isArray(group.recorded_units) ? (group.recorded_units as string[]) : []
      const failedEntries = Number(group.failed_entries ?? 0)
      const failedAmount = Number(group.failed_amount ?? 0)
      return {
        capability: String(group.capability ?? ''),
        name: String(group.name ?? group.capability ?? ''),
        unit: String(group.unit_text ?? group.unit ?? ''),
        entries: Number(group.entries ?? 0),
        quantity: Number(group.quantity ?? 0),
        amount: money(group.amount),
        failed: failedEntries ? (failedAmount > 0 ? `${failedEntries} 笔 · ${money(failedAmount)}` : `${failedEntries} 笔 · 不计费`) : '—',
        reconciliation: `已确认 ${money(group.confirmed_amount)} · 待对账 ${money(group.pending_amount)}`,
        unitNote: mismatch
          ? `${mismatch} 条按「${recorded.join('、') || '未记'}」记，字典按「${String(group.unit || '')}」`
          : '一致',
      }
    })
}

export function statementSummary(data?: Row | null): string {
  if (!data || !data.totals) return '暂无用量记录，产生生成任务后这里按能力出账单'
  const totals = data.totals as Row
  const failedEntries = Number(totals.failed_entries ?? 0)
  const failedAmount = Number(totals.failed_amount ?? 0)
  const failedText = failedEntries
    ? `失败 ${failedEntries} 条${failedAmount > 0 ? ` ${money(failedAmount)}` : '（不计费）'}`
    : '没有失败调用'
  return (
    `共 ${Number(totals.entries ?? 0)} 条用量、` +
    `金额 ${money(totals.amount)}，${failedText}；` +
    `已确认 ${money((data.reconciliation as Row)?.confirmed)}`
  )
}

export function statementHintsOf(data?: Row | null): string[] {
  const hints = Array.isArray(data?.hints) ? (data?.hints as string[]) : []
  return hints.filter((item) => String(item ?? '').trim())
}
