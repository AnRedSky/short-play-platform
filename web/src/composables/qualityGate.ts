import type { Row } from '../services/types.ts'
import { budgetText, budgetUsedUp } from './videoGate'

/** 报告结论与返工台账共用的状态口径；旧数据没有 status 时按待处理处理。 */
const CLOSED_ISSUE_STATUS = ['已修复', '已关闭', '已确认', '已豁免']

export function issueStatus(issue: Row): string {
  return String(issue.status ?? '待处理')
}

export function issueClosed(issue: Row): boolean {
  return CLOSED_ISSUE_STATUS.includes(issueStatus(issue))
}

export function highRiskIssues(issues: Row[]): Row[] {
  return issues.filter((issue) => String(issue.level ?? '') === '高' && !issueClosed(issue))
}

/**
 * 报告人工通过门禁。质量报告必须先关闭高风险项，才能从待复核/阻断转为通过；
 * 中低风险项允许在确认说明中记录放行依据。
 */
export function reportPassBlockReason(report: Row | null | undefined, issues: Row[]): string {
  if (!report) return '未找到质检报告，无法确认通过'
  if (String(report.result ?? '') === 'PASS') return '该报告已通过，无需重复确认'
  const high = highRiskIssues(issues)
  if (high.length) {
    const first = high[0]
    return `报告仍有 ${high.length} 项高风险问题未关闭（${first.dim ?? '未命名维度'} · ${first.where ?? '未标注位置'}），请完成返工并重新质检后再通过`
  }
  if (!issues.length && Number(report.fail ?? 0) > 0) {
    return `报告记录 ${report.fail} 个阻断项但问题明细未同步，暂不能通过`
  }
  return ''
}

export function qualityRunBlockReason(project?: Row | null): string {
  if (!project) return '未选择项目，无法执行质检'
  if (budgetUsedUp(project)) return `项目预算已用尽（${budgetText(project)}），不能发起新的质检`
  return ''
}

/** 质检报告只写进处于该阶段的项目，口径与服务端一致。 */
export const QUALITY_RUN_STAGE = '质量检测中'

/**
 * 质检的阶段门禁。服务端要求项目在「质量检测中」才收报告，界面上不先说的话，
 * 人会先把检测层级、对象、版本填完再撞一个冲突错误，还不知道该去哪儿改。
 * 阶段没读到时不冒充通过、也不硬性拦下，交给服务端判定。
 */
export function qualityStageBlockReason(project?: Row | null): string {
  if (!project) return ''
  const status = String(project.status ?? '').trim()
  if (!status || status === QUALITY_RUN_STAGE) return ''
  return `项目当前在「${status}」，质检报告只能写进「${QUALITY_RUN_STAGE}」的项目；先在「生命周期与状态机」把项目推进到该阶段`
}

/** 同一对象只允许一个进行中返工；3 轮封顶后必须转人工，不再继续自动创建。 */
export function reworkCreateBlockReason(
  target: string,
  type: string,
  rows: Row[],
  project?: Row | null,
): string {
  const trimmed = String(target ?? '').trim()
  if (!trimmed) return '请填写返工对象（镜头、分集或音频 ID）'
  if (!String(type ?? '').trim()) return '请选择返工原因'
  const same = rows.filter((row) => {
    if (String(row.target ?? '').trim() !== trimmed) return false
    return !project?.id || !row.project || String(row.project) === String(project.id)
  })
  const active = same.find((row) => String(row.status ?? '') === '进行中')
  if (active) return `对象 ${trimmed} 已有进行中的返工单 ${active.id}，完成或转人工后再创建`
  const manual = same.find((row) => String(row.status ?? '') === '转人工')
  if (manual) return `对象 ${trimmed} 已有转人工返工单 ${manual.id}，需人工决策后才能继续`
  const maxRound = same.reduce((max, row) => Math.max(max, Number(row.round ?? 0)), 0)
  if (maxRound >= 3) return `对象 ${trimmed} 已返工 ${maxRound} 轮，达到 3 轮上限，需转人工决策`
  if (budgetUsedUp(project ?? undefined)) return `项目预算已用尽（${budgetText(project ?? undefined)}），不能新建返工`
  return ''
}

export function nextReworkRound(rows: Row[], target: string): number {
  const trimmed = String(target ?? '').trim()
  const maxRound = rows
    .filter((row) => String(row.target ?? '').trim() === trimmed)
    .reduce((max, row) => Math.max(max, Number(row.round ?? 0)), 0)
  return maxRound + 1
}

const SEVERITY_TEXT: Record<string, string> = { blocker: '阻断级', warning: '警示级' }

/** 规则严重级别只对页面说中文，服务端仍用 blocker/warning 落库。 */
export function ruleSeverityLabel(rule: Row): string {
  const raw = String(rule.severity ?? '')
  return SEVERITY_TEXT[raw] ?? (raw || '未定级')
}

/** 生效范围为空表示只在规则自身层级生效，不额外解释成“全局”。 */
export function ruleScopeText(rule: Row): string {
  const scope = Array.isArray(rule.scope) ? rule.scope.map((item) => String(item)) : []
  if (!scope.length) return `仅${String(rule.level ?? '本层级')}`
  return `另生效于 ${scope.join('、')}`
}

/** 规则库行上的版本口径：版本号缺失按首版展示，停用规则单独说明。 */
export function ruleVersionText(rule: Row): string {
  const version = Number(rule.version ?? 1)
  return `${rule.enabled === false ? '已停用' : '启用'} · 第 ${version} 版`
}

/** 规则参数以“键=值”逐行编辑，读回时保留数字与开关语义。 */
export function ruleParamsText(rule: Row): string {
  const params = (rule.params ?? {}) as Record<string, unknown>
  return Object.entries(params)
    .map(([key, value]) => `${key}=${String(value)}`)
    .join('\n')
}

export function parseRuleParams(text: string): Record<string, number | string | boolean> {
  const result: Record<string, number | string | boolean> = {}
  for (const line of String(text ?? '').split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const index = trimmed.indexOf('=')
    const key = (index < 0 ? trimmed : trimmed.slice(0, index)).trim()
    const raw = index < 0 ? '' : trimmed.slice(index + 1).trim()
    if (!key) continue
    if (raw === 'true' || raw === 'false') {
      result[key] = raw === 'true'
    } else if (raw !== '' && Number.isFinite(Number(raw))) {
      result[key] = Number(raw)
    } else {
      result[key] = raw
    }
  }
  return result
}

/** 调整规则前的检查：必须说明改动原因，且至少要有一处不同版本的变化。 */
export function ruleUpdateBlockReason(rule: Row, note: string): string {
  if (!String(rule.code ?? '').trim()) return '未选中规则，无法调整'
  if (!String(note ?? '').trim()) return '请填写调整原因，版本记录需要可追溯'
  return ''
}
