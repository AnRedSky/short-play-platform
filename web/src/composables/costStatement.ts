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

/** 账单逐能力行：数量带计费单位，金额与失败金额分开，口径异常单独写一句。 */
export function toStatementRows(groups?: Row[] | null): StatementRow[] {
  return (groups ?? [])
    .filter((group) => group && String(group.capability ?? '').trim())
    .map((group) => {
      const mismatch = Number(group.unit_mismatch_entries ?? 0)
      const recorded = Array.isArray(group.recorded_units) ? (group.recorded_units as string[]) : []
      return {
        capability: String(group.capability ?? ''),
        name: String(group.name ?? group.capability ?? ''),
        unit: String(group.unit_text ?? group.unit ?? ''),
        entries: Number(group.entries ?? 0),
        quantity: Number(group.quantity ?? 0),
        amount: money(group.amount),
        failed: Number(group.failed_amount ?? 0) > 0 ? money(group.failed_amount) : '—',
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
  return (
    `共 ${Number(totals.entries ?? 0)} 条用量、` +
    `金额 ${money(totals.amount)}，失败 ${money(totals.failed_amount)}；` +
    `已确认 ${money((data.reconciliation as Row)?.confirmed)}`
  )
}

export function statementHintsOf(data?: Row | null): string[] {
  const hints = Array.isArray(data?.hints) ? (data?.hints as string[]) : []
  return hints.filter((item) => String(item ?? '').trim())
}
