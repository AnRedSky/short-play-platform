import type { Row } from '../types.ts'

export interface VoiceProfileDto {
  id: string
  code: string
  project_id: string
  character_name: string
  language: string
  timbre: string
  rate: string
  emotion_range: string
  coverage: string
  rights_note: string
  rights_expires_on?: string | null
  rights_blocked?: boolean
  status: string
}

export interface AudioAssetDto {
  id: string
  code: string
  project_id: string
  kind: string
  name: string
  source: string
  rights_note: string
  rights_expires_on?: string | null
  rights_blocked?: boolean
  used_in: string
  mix_note: string
  status: string
}

export interface SubtitleDto {
  id: string
  project_id: string
  episode_number: number
  version: string
  line_count: number
  timeline_note: string
  review_status: string
  style_note: string
  status: string
}

/**
 * 页面行与后端回执字段不同构，统一在这里投影。
 * 演示集合里已经是页面行形状，真实回执是后端字段，按顺序取第一个存在的键，
 * 两条通道共用同一份投影，不再按运行模式分支。
 */
function pick(row: Record<string, unknown>, ...keys: string[]): string {
  for (const key of keys) {
    const value = row[key]
    if (value !== undefined && value !== null && value !== '') return String(value)
  }
  return '—'
}

function pickRaw(row: Record<string, unknown>, ...keys: string[]): unknown {
  for (const key of keys) {
    if (row[key] !== undefined && row[key] !== null) return row[key]
  }
  return undefined
}

function asRecord(row: unknown): Record<string, unknown> {
  return (row ?? {}) as Record<string, unknown>
}

/** 演示数据与真实回执共用一套页面字段：`id` 展示业务编号，内部标识单独放 `recordId`。 */
export function toVoiceProfileRow(input: unknown): Row {
  const row = asRecord(input)
  return {
    id: pick(row, 'code', 'id'),
    recordId: pickRaw(row, 'recordId', 'id'),
    project: pick(row, 'project_id', 'project'),
    char: pick(row, 'character_name', 'char'),
    lang: pick(row, 'language', 'lang'),
    timbre: pick(row, 'timbre'),
    rate: pick(row, 'rate'),
    emotion: pick(row, 'emotion_range', 'emotion'),
    coverage: pick(row, 'coverage'),
    rights: pick(row, 'rights_note', 'rights'),
    validUntil: pick(row, 'rights_expires_on', 'validUntil'),
    status: pick(row, 'status'),
    blocked: Boolean(pickRaw(row, 'rights_blocked', 'blocked')),
  }
}

export function toAudioAssetRow(input: unknown): Row {
  const row = asRecord(input)
  return {
    id: pick(row, 'code', 'id'),
    recordId: pickRaw(row, 'recordId', 'id'),
    project: pick(row, 'project_id', 'project'),
    type: pick(row, 'kind', 'type'),
    name: pick(row, 'name'),
    source: pick(row, 'source'),
    rights: pick(row, 'rights_note', 'rights'),
    validUntil: pick(row, 'rights_expires_on', 'validUntil'),
    used: pick(row, 'used_in', 'used'),
    mix: pick(row, 'mix_note', 'mix'),
    status: pick(row, 'status'),
    blocked: Boolean(pickRaw(row, 'rights_blocked', 'blocked')),
  }
}

export function toSubtitleRow(input: unknown): Row {
  const row = asRecord(input)
  const ep = pick(row, 'episode_number', 'ep')
  const version = pick(row, 'version')
  const lipSync = (row.lip_sync ?? row.lipSync ?? null) as Record<string, unknown> | null
  return {
    id: pickRaw(row, 'id') ? String(row.id) : `${pick(row, 'project_id', 'project')}:${ep}:${version}`,
    recordId: pickRaw(row, 'recordId', 'id'),
    project: pick(row, 'project_id', 'project'),
    ep,
    version,
    lines: pickRaw(row, 'line_count', 'lines') ?? 0,
    timeline: pick(row, 'timeline_note', 'timeline'),
    asr: pick(row, 'review_status', 'asr'),
    style: pick(row, 'style_note', 'style'),
    status: pick(row, 'status'),
    // 口型结论：按集取最新一张校验单，页面直接展示状态、编号与失败镜头。
    lipSyncId: lipSync ? String(lipSync.id ?? '') : '',
    lipSyncCode: lipSync ? String(lipSync.code ?? '—') : '—',
    lipSyncStatus: lipSync ? String(lipSync.status ?? '—') : '未提交',
    lipSyncShots: lipSync
      ? ((lipSync.failed_shots ?? lipSync.failedShots ?? []) as string[]).join('、')
      : '',
    lipSyncOffset: lipSync ? Number(lipSync.offset_ms ?? 0) : 0,
    lipSyncBlocked: lipSync ? String(lipSync.status ?? '') === '未通过' : false,
  }
}

export function toVoiceProfileBody(payload: Record<string, unknown>) {
  return {
    project: String(payload.project ?? ''),
    character_name: String(payload.char ?? ''),
    language: String(payload.lang ?? '普通话'),
    timbre: String(payload.timbre ?? ''),
    rate: String(payload.rate ?? ''),
    emotion_range: String(payload.emotion ?? ''),
    coverage: String(payload.coverage ?? ''),
    rights_note: String(payload.rights ?? ''),
    rights_expires_on: String(payload.validUntil ?? ''),
  }
}

export function toAudioAssetBody(payload: Record<string, unknown>) {
  return {
    project: String(payload.project ?? ''),
    kind: String(payload.type ?? '配乐'),
    name: String(payload.name ?? ''),
    source: String(payload.source ?? ''),
    rights_note: String(payload.rights ?? ''),
    rights_expires_on: String(payload.validUntil ?? ''),
    used_in: String(payload.used ?? ''),
    mix_note: String(payload.mix ?? ''),
  }
}
