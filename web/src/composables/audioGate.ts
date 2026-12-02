import type { Row } from '../services/types.ts'

export interface RightsWindow {
  date: Date | null
  daysLeft: number | null
}

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate())
}

export function parseDateOnly(value: unknown): Date | null {
  const match = String(value ?? '').match(/(\d{4})-(\d{2})-(\d{2})/)
  if (!match) return null
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  return Number.isNaN(date.getTime()) ? null : date
}

export function rightsWindow(row: Row, now = new Date()): RightsWindow {
  const date = parseDateOnly(row.validUntil ?? row.rights)
  if (!date) return { date: null, daysLeft: null }
  const diff = Math.round((startOfDay(date).getTime() - startOfDay(now).getTime()) / 86_400_000)
  return { date, daysLeft: diff }
}

function textOf(row: Row): string {
  return `${String(row.rights ?? '')} ${String(row.status ?? '')}`
}

function hasMissingRights(row: Row): boolean {
  const text = textOf(row)
  return !String(row.rights ?? '').trim() || /授权不明确|待补授权|授权缺失|阻断交付/.test(text)
}

export function entitlementBlockReason(row: Row, label: string, now = new Date()): string | null {
  if (hasMissingRights(row)) return `${label}授权依据不完整，不能用于生成；请先补授权或续期`
  if (String(row.status ?? '').includes('停用')) return `${label}已停用，不能用于生成`
  if (/待复核|到期/.test(String(row.status ?? ''))) return `${label}状态为「${row.status}」，需复核授权后才能使用`
  const window = rightsWindow(row, now)
  if (!window.date) return `${label}未登记授权到期日，不能用于生成；请补充有效期`
  if ((window.daysLeft ?? 0) < 0) return `${label}授权已于 ${String(row.validUntil)} 到期，不能用于生成；请先续期`
  return null
}

export function voiceBlockReason(profile: Row | undefined, now = new Date()): string | null {
  if (!profile) return '未找到对应音色档案，不能生成对白'
  if (String(profile.status ?? '') !== '启用') {
    return `音色 ${profile.id} 状态为「${profile.status}」，需复核授权后才能使用`
  }
  return entitlementBlockReason(profile, `音色 ${profile.id}`, now)
}

export function audioAssetBlockReason(asset: Row | undefined, now = new Date()): string | null {
  if (!asset) return '未找到音频资产，不能用于混音'
  // 展示用业务编号，缺失时退回内部标识，避免提示里出现空串。
  const label = String(asset.code ?? '') || String(asset.id ?? '')
  if (String(asset.status ?? '') === '阻断') return `音频资产 ${label} 已被阻断，不能用于混音`
  return entitlementBlockReason(asset, `音频资产 ${label}`, now)
}

export function expiringSoon(row: Row, now = new Date(), days = 7): boolean {
  const window = rightsWindow(row, now)
  return window.daysLeft !== null && window.daysLeft >= 0 && window.daysLeft <= days
}

export function extractVoiceProfileId(value: unknown): string {
  return String(value ?? '').match(/VO-\d+/)?.[0] ?? ''
}

export function dialogueScopeRows(rows: Row[], scope: unknown): Row[] {
  if (String(scope) === 'all') return rows
  return rows.filter((row) => ['待生成', '已退回', '待'].includes(String(row.status ?? '')))
}

export function findActiveAudioTask(tasks: Row[], ep: unknown, profile: string): Row | null {
  return tasks.find((task) => (
    String(task.kind ?? '') === '音频合成'
    && String(task.config ?? '') === profile
    && Number(task.ep) === Number(ep)
    && String(task.input ?? '').startsWith('批量对白')
    && ['待执行', '排队中', '执行中'].includes(String(task.status ?? ''))
  )) ?? null
}

export function dialogueBatchBlockReason(
  rows: Row[],
  profile: Row | undefined,
  project: Row | undefined,
  tasks: Row[],
  scope: unknown,
  now = new Date(),
): string | null {
  const targets = dialogueScopeRows(rows, scope)
  if (!targets.length) return '当前没有待生成对白的镜头；请切换范围或先补齐台词'
  if (!profile) return '请先选择有效的音色档案'
  const voiceBlocked = voiceBlockReason(profile, now)
  if (voiceBlocked) return voiceBlocked
  if (Number(project?.budget ?? 0) > 0 && Number(project?.actual ?? 0) >= Number(project?.budget ?? 0)) {
    return `预算已用 100%（¥${Number(project?.actual ?? 0).toLocaleString('zh-CN')} / ¥${Number(project?.budget ?? 0).toLocaleString('zh-CN')}），不能提交批量配音`
  }
  const active = [...new Set(targets.map((row) => Number(row.ep)))].find((ep) => findActiveAudioTask(tasks, ep, String(profile.id)))
  if (active) return `第 ${active} 集已有使用音色 ${profile.id} 的进行中批量配音任务，不能重复提交`
  return null
}

const LIP_SYNC_ACTIVE = ['待校验', '校验中']
const LIP_SYNC_FAILED = '未通过'

export interface LipSyncSummary {
  latest: Row | null
  active: Row | null
  failed: Row | null
}

/** 口型校验单按提交号倒序取最近一条；进行中与未通过分别暴露，供提交与出片各用一处。 */
export function lipSyncCheckSummary(checks: Row[]): LipSyncSummary {
  const sorted = [...checks].sort(
    (a, b) => Number(b.submission_no ?? b.submissionNo ?? 0) - Number(a.submission_no ?? a.submissionNo ?? 0),
  )
  const latest = sorted[0] ?? null
  const active = sorted.find((row) => LIP_SYNC_ACTIVE.includes(String(row.status ?? ''))) ?? null
  const failed = latest && String(latest.status ?? '') === LIP_SYNC_FAILED ? latest : null
  return { latest, active, failed }
}

function lipSyncShots(row: Row): string {
  const shots = (row.failed_shots ?? row.failedShots ?? []) as unknown
  return Array.isArray(shots) ? shots.map((item) => String(item)).join('、') : ''
}

/** 结论展示：编号、状态、偏移与失败镜头一句说清，未提交时明确说「尚无校验单」。 */
export function lipSyncConclusionText(checks: Row[]): string {
  const { latest } = lipSyncCheckSummary(checks)
  if (!latest) return '本集尚无口型校验单'
  const code = String(latest.code ?? latest.id ?? '')
  const status = String(latest.status ?? '')
  const offset = Number(latest.offset_ms ?? latest.offsetMs ?? 0)
  const shots = lipSyncShots(latest)
  const tail = shots ? `，失败镜头：${shots}` : ''
  return `${code} · ${status}（最大偏移 ${offset} 毫秒${tail}）`
}

/** 成片闸门：只有最新一次结论为未通过才阻断，未提交或进行中都不拦。 */
export function lipSyncOutputBlockReason(checks: Row[]): string {
  const { failed } = lipSyncCheckSummary(checks)
  if (!failed) return ''
  const ep = String(failed.episode_number ?? failed.ep ?? '')
  const offset = Number(failed.offset_ms ?? failed.offsetMs ?? 0)
  const shots = lipSyncShots(failed) || '未点名镜头'
  const episode = ep ? `第 ${ep} 集` : '本集'
  return `${episode}口型校验未通过（最大偏移 ${offset} 毫秒，失败镜头：${shots}），需重做后再输出成片`
}

export interface AudioGateSummary {
  ok: boolean
  headline: string
  groups: { group: string; items: number; passed: number; failed: number }[]
  failures: string[]
}

/** 门禁结论：一句话给出通过与否，未通过项逐条带集号与对象，不压成「未通过」。 */
export function audioGateSummary(gate: Row | null | undefined): AudioGateSummary {
  const row = (gate ?? {}) as Row
  const summary = (row.summary ?? {}) as Row
  const failed = Number(summary.failed ?? 0)
  const items = Number(summary.items ?? 0)
  const passed = Number(summary.passed ?? 0)
  const episodes = Number(summary.episodes ?? 0)
  const rawFailures = Array.isArray(row.failed) ? (row.failed as Row[]) : []
  const failures = rawFailures.map((item) => {
    const episode = Number(item.episode ?? 0)
    const prefix = episode ? `第 ${episode} 集 · ` : ''
    const detail = String(item.detail ?? '')
    return `${prefix}${String(item.object ?? '')}｜${detail}`
  })
  const groups = Array.isArray(row.by_group)
    ? (row.by_group as Row[]).map((item) => ({
        group: String(item.group ?? ''),
        items: Number(item.items ?? 0),
        passed: Number(item.passed ?? 0),
        failed: Number(item.failed ?? 0),
      }))
    : []
  return {
    ok: failed === 0,
    headline:
      failed === 0
        ? `门禁通过：${episodes} 集共 ${items} 项，逐项已核`
        : `门禁未通过：${episodes} 集共 ${items} 项，${failed} 项需处理（已通过 ${passed} 项）`,
    groups,
    failures,
  }
}

export function lipSyncBlockReason(  subtitles: Row[],
  checks: Row[],
  ep: unknown,
  project: Row | undefined,
): string | null {
  const rows = subtitles.filter((row) => Number(row.ep) === Number(ep))
  if (!rows.length) return `第 ${ep} 集暂无字幕版本，不能提交口型校验；请先完成字幕`
  if (rows.some((row) => ['需重做', '待处理', '待校对', '待'].includes(String(row.status ?? '')))) {
    return `第 ${ep} 集字幕未通过校对（${rows.map((row) => row.status).join(' / ')}），不能提交口型校验`
  }
  const { active } = lipSyncCheckSummary(checks)
  if (active) {
    const code = String(active.code ?? active.id ?? '')
    return `第 ${ep} 集已有进行中的口型校验 ${code}（${active.status}），不能重复提交`
  }
  if (Number(project?.budget ?? 0) > 0 && Number(project?.actual ?? 0) >= Number(project?.budget ?? 0)) {
    return '预算已用 100%，不能提交口型校验'
  }
  return null
}
