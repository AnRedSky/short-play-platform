/**
 * 导出阶段记录读取：把后端成片回执整理成页面能直接铺开的形状。
 *
 * 后端按「集号升序、同集新在前」返回成片记录，页面不再自行排序或猜版本，
 * 避免同一集多条记录时把旧版当成最新版。
 */
import type { Row } from '../../../../services/types.ts'
import { variantsSummary } from '../../../../composables/outputVariants'

export interface OutputDigest {
  /** 成片记录编号，如 EO-SP-10001-E01。 */
  code: string
  duration: string
  status: string
  timeline: string
  size: string
  at: string
}

export interface BatchFailure {
  episode: number
  reason: string
}

function text(value: unknown): string {
  return value === undefined || value === null ? '' : String(value)
}

function num(value: unknown): number {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

/** 取某集的全部成片记录；调用方不需要关心顺序，最新一条排在最前。 */
export function episodeOutputs(rows: Row[], episode: number): Row[] {
  return rows.filter((row) => num(row.no) === Number(episode))
}

/** 取某集最新一条成片记录：后端已把同集新记录排在前面，这里只做取首。 */
export function latestOutput(rows: Row[], episode: number): Row | undefined {
  return episodeOutputs(rows, episode)[0]
}

/** 成片回执整理成展示用字段；缺失字段留空而不是编造默认值。 */
export function outputDigest(row?: Row): OutputDigest | null {
  if (!row) return null
  const bytes = num(row.size_bytes)
  return {
    code: text(row.id),
    duration: text(row.duration),
    status: text(row.status),
    timeline: text(row.timeline),
    size: bytes > 0 ? `${(bytes / 1024 / 1024).toFixed(1)} 兆` : '',
    at: text(row.at),
  }
}

/** 单集导出成功后的提示文案：带集号、时长与记录编号，便于回查。 */
export function renderSuccessText(row: Row | undefined, episode: number): string {
  const digest = outputDigest(row)
  if (!digest) return `第 ${episode} 集成片已生成`
  const parts = [`第 ${episode} 集成片已生成`]
  if (digest.duration) parts.push(`时长 ${digest.duration}`)
  if (digest.code) parts.push(`记录 ${digest.code}`)
  // 多规格产出：渲染回执里带档位时一并说明，用户不必进成片页才能知道出了几档。
  const variants = variantsSummary(Array.isArray(row?.variants) ? (row?.variants as Row[]) : [])
  if (variants) parts.push(variants)
  return parts.join('，')
}

/** 批量导出回执：成功条数与逐集失败原因，失败原因用后端原文，不套笼统话术。 */
export function readBatchReport(report: Row | undefined): {
  requested: number
  created: number
  failures: BatchFailure[]
  summary: string
} {
  const requested = num(report?.requested)
  const created = num(report?.created)
  const raw = Array.isArray(report?.failed) ? (report?.failed as Row[]) : []
  const failures = raw.map((item) => ({
    episode: num(item.episode ?? item.episode_number),
    reason: text(item.message ?? item.reason ?? item.detail) || '后端未给出原因',
  }))
  const summary = failures.length
    ? `共提交 ${requested} 集，成功 ${created} 集，失败 ${failures.length} 集`
    : `共提交 ${requested} 集，全部成功`
  return { requested, created, failures, summary }
}

/** 失败原因汇总成一句可读文字：集号与原因成对出现，不合并成一句「部分失败」。 */
export function failureLines(failures: BatchFailure[]): string[] {
  return failures.map((item) => `第 ${item.episode} 集：${item.reason}`)
}

/** 成片来源：后端按「系统渲染」与「人工上传」两档标记，缺失时说明未记录。 */
export function outputSourceLabel(row?: Row): string {
  return text(row?.source_text ?? row?.source) || '未记录'
}

/** 人工成片是否已通过单集独立质检；系统渲染的成片走整剧质检，不在这一项判定。 */
export function manualQcPassed(row?: Row): boolean {
  if (!row) return false
  if (outputSourceLabel(row) !== '人工上传') return true
  return text(row.qc_result) === '通过'
}

/** 独立质检结论的中文口径：没有成片、无需单检、待检、通过与不通过。 */
export function manualQcText(row?: Row): string {
  if (!row) return '尚无成片'
  if (outputSourceLabel(row) !== '人工上传') return '系统渲染无需单集质检'
  return text(row.qc_result) || '待检'
}

/** 人工成片登记成功后的提示：把来源与下一步质检要求一次说清。 */
export function manualUploadText(row: Row | undefined, episode: number): string {
  const source = outputSourceLabel(row)
  return `第 ${episode} 集人工成片已登记（来源：${source}），需单集独立质检通过后才可参与交付。`
}
