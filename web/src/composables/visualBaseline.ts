import type { Row } from '../services/types.ts'

export type BaselineRow = {
  characterId: string
  name: string
  versionText: string
  coverageText: string
  alert: string
  tone: 'ok' | 'warn' | 'bad' | 'idle'
  hasBaseline: boolean
}

/** 基线概览逐角色成行：没有基线、已定但未挂、挂齐、有偏离，四种状态一眼分开。 */
export function toBaselineRows(rows?: Row[] | null): BaselineRow[] {
  return (rows ?? [])
    .filter((row) => row && String(row.character_id ?? '').trim())
    .map((row) => {
      const coverage = (row.coverage ?? {}) as Row
      const episodes = Number(coverage.episodes ?? 0)
      const matched = Number(coverage.matched ?? 0)
      const deviated = Number(coverage.deviated ?? 0)
      const pending = Number(coverage.pending ?? 0)
      const hasBaseline = Number(row.baseline_version ?? 0) > 0
      let tone: BaselineRow['tone'] = 'idle'
      if (deviated > 0) tone = 'bad'
      else if (pending > 0 || (hasBaseline && episodes === 0)) tone = 'warn'
      else if (matched > 0) tone = 'ok'
      return {
        characterId: String(row.character_id ?? ''),
        name: String(row.character_name ?? ''),
        versionText: hasBaseline ? `基线 v${row.baseline_version}` : '未定基线',
        coverageText: episodes
          ? `挂 ${episodes} 集 · 一致 ${matched} · 待核 ${pending} · 偏离 ${deviated}`
          : '未挂到任何集',
        alert: String(row.alert ?? ''),
        tone,
        hasBaseline,
      }
    })
}

export function baselineSummary(data?: Row | null): string {
  const text = String(data?.text ?? '').trim()
  return text || '尚未建立角色视觉基线，先把主要角色的脸钉下来'
}

/** 挂载回执：先给本次校验的三类计数，有偏离再补一条具体原因。 */
export function baselineResultText(check?: Row | null): string {
  if (!check) return '挂载完成，未返回校验结果'
  const deviations = Array.isArray(check.deviations) ? (check.deviations as Row[]) : []
  const head =
    `本次校验 ${Number(check.checked ?? 0)} 集：` +
    `一致 ${Number(check.matched ?? 0)}、待核 ${Number(check.pending ?? 0)}、` +
    `偏离 ${Number(check.deviated ?? 0)}`
  const first = deviations[0]
  if (!first) return head
  return `${head}；第 ${Number(first.episode_number ?? 0)} 集：${String(first.reason ?? '')}`
}

export function baselineActionHint(row: BaselineRow): string {
  if (!row.hasBaseline) return '先定基线再挂集'
  if (row.tone === 'ok') return '已覆盖，可重挂刷新校验'
  return '点一下把当前基线挂到全剧各集'
}
