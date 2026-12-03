import type { Row } from '../services/types.ts'

const RESULT_LABELS: Record<string, string> = {
  PASS: '通过',
  REVIEW_REQUIRED: '待复核',
  FAIL: '未通过',
}

export function seriesResultLabel(result: unknown): string {
  const key = String(result ?? '')
  return RESULT_LABELS[key] ?? (key || '待复核')
}

export function seriesResultTone(result: unknown): 'ok' | 'warn' | 'bad' {
  const key = String(result ?? '')
  if (key === 'PASS') return 'ok'
  if (key === 'FAIL') return 'bad'
  return 'warn'
}

/** 覆盖口径：先给集数，再给各档结论，最后点出未质检集数——一眼看出报告全不全。 */
export function seriesCoverageText(report: Row | null): string {
  if (!report) return '尚未生成整剧报告'
  const totals = (report.totals ?? {}) as Record<string, number>
  return [
    `${totals.episodes ?? 0} 集计划`,
    `${totals.covered ?? 0} 集已出结论`,
    `通过 ${totals.pass ?? 0}`,
    `待复核 ${totals.review ?? 0}`,
    `未通过 ${totals.fail ?? 0}`,
    `未质检 ${totals.missing ?? 0}`,
  ].join(' · ')
}

export function missingEpisodesText(report: Row | null): string {
  const missing = Array.isArray(report?.missingEpisodes) ? (report?.missingEpisodes as number[]) : []
  if (!missing.length) return '全部集已出结论'
  return `待质检：${missing.map((number) => `第 ${number} 集`).join('、')}`
}

export function topRules(report: Row | null, limit = 5): Row[] {
  const rows = Array.isArray(report?.rules) ? (report?.rules as Row[]) : []
  return rows.slice(0, Math.max(1, limit))
}

/** 规则行文案：影响几集、其中几处阻断，比单看条数更能判断该先修哪条规则。 */
export function ruleLine(row: Row): string {
  const episodes = String(row.episodesText ?? '')
  return `${episodes || '—'} · 命中 ${row.items ?? 0} 处 · 阻断 ${row.blocking ?? 0} 处`
}

export function characterLine(row: Row): string {
  const episodes = String(row.episodesText ?? '—')
  const version = row.baselineVersion ? `基线第 ${row.baselineVersion} 版` : '未定基线'
  return `${episodes} · ${version} · ${String(row.text ?? '')}`
}

export function episodeLine(row: Row): string {
  const label = String(row.resultLabel ?? '未质检')
  const issue = Number(row.issues ?? 0)
  return issue ? `${label} · 问题 ${issue} 项` : label
}

export function consistencyLine(row: Row): string {
  const episode = row.episode ? `第 ${row.episode} 集` : '整剧'
  return `${episode} · ${String(row.level ?? '')} · ${String(row.text ?? '')}`
}

/** 有阻断或未质检集时提示下一步动作；全部通过时返回空串。 */
export function seriesActionHint(report: Row | null): string {
  if (!report) return ''
  const totals = (report.totals ?? {}) as Record<string, number>
  if ((totals.missing ?? 0) > 0) return '还有集没跑质检，补齐后整剧结论才成立'
  if ((totals.fail ?? 0) > 0) return '存在未通过集，返工后需重新质检才能闭环'
  if ((totals.consistencyBlocking ?? 0) > 0) return '交付一致性有阻断差异，先处理再出包'
  // 「还没终审」不是质量问题，但整剧结论同样不能算成立。
  if ((totals.consistencyPending ?? 0) > 0) return '有集尚未通过终审，终审通过后整剧结论才成立'
  if ((totals.characters ?? 0) > 0) return '角色跨集问题需人工复核，确认是否统一返工'
  return ''
}
