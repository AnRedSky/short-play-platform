/** 剧本版本快照：本机保留完整快照，同时把最近几份随项目内容同步云端，换设备仍可对比与恢复。 */
import type { ContentStore } from './model'

export interface ScriptVersionRecord {
  id: string
  name: string
  reason: string
  at: string
  by: string
  content: ContentStore
  episodes: number
  reviewed: number
  note: string
}

const VERSION_KEY = 'sp_script_versions_v1'
/** 云端只带最近几份，避免整份内容里再套版本、越存越大。 */
export const VERSION_LEDGER_KEY = 'script.versions'
const CLOUD_LIMIT = 6

/** 快照里不能再带版本账本，否则每存一版都把上一版的账本一起复制进去。 */
export function withoutVersionLedger(content: ContentStore): ContentStore {
  if (!(VERSION_LEDGER_KEY in content)) return content
  const next = { ...content }
  delete next[VERSION_LEDGER_KEY]
  return next
}

export function readCloudVersions(content: ContentStore): ScriptVersionRecord[] {
  const raw = content[VERSION_LEDGER_KEY]?.items
  if (typeof raw !== 'string' || !raw.trim()) return []
  try {
    const rows = JSON.parse(raw) as unknown
    if (!Array.isArray(rows)) return []
    return rows
      .map((row) => row as Record<string, unknown>)
      .filter((row) => row.id && row.name && row.content && typeof row.content === 'object')
      .map((row) => ({
        id: String(row.id),
        name: String(row.name),
        reason: String(row.reason ?? ''),
        at: String(row.at ?? ''),
        by: String(row.by ?? ''),
        content: row.content as ContentStore,
        episodes: Number(row.episodes ?? 0),
        reviewed: Number(row.reviewed ?? 0),
        note: String(row.note ?? ''),
      }))
  } catch {
    return []
  }
}

/** 本机记录优先，云端只补本机没有的编号；换设备后仍能看到同一份版本清单。 */
export function mergeVersions(local: ScriptVersionRecord[], cloud: ScriptVersionRecord[]): ScriptVersionRecord[] {
  const seen = new Set(local.map((row) => row.id))
  return [...local, ...cloud.filter((row) => !seen.has(row.id))]
}

/** 把最近几份版本写进项目内容，供云端同步；快照内部先剥掉版本账本。 */
export function withVersionLedger(content: ContentStore, records: ScriptVersionRecord[]): ContentStore {
  const items = records.slice(0, CLOUD_LIMIT).map((row) => ({ ...row, content: withoutVersionLedger(row.content) }))
  return { ...content, [VERSION_LEDGER_KEY]: { items: JSON.stringify(items) } }
}

function readAll(): Record<string, ScriptVersionRecord[]> {
  if (typeof localStorage === 'undefined') return {}
  try {
    const raw = localStorage.getItem(VERSION_KEY)
    return raw ? (JSON.parse(raw) as Record<string, ScriptVersionRecord[]>) : {}
  } catch {
    return {}
  }
}

function writeAll(value: Record<string, ScriptVersionRecord[]>) {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(VERSION_KEY, JSON.stringify(value))
}

export function loadVersions(projectId: string): ScriptVersionRecord[] {
  if (!projectId) return []
  return readAll()[projectId] ?? []
}

export function createVersion(input: {
  projectId: string
  name: string
  reason: string
  by: string
  content: ContentStore
  episodes: number
  reviewed: number
}): ScriptVersionRecord {
  const at = new Date()
  const record: ScriptVersionRecord = {
    id: `SVR-${at.getTime()}`,
    name: input.name,
    reason: input.reason,
    at: at.toLocaleString('zh-CN', { hour12: false }),
    by: input.by,
    content: JSON.parse(JSON.stringify(input.content)) as ContentStore,
    episodes: input.episodes,
    reviewed: input.reviewed,
    note: `保存时正文覆盖 ${input.episodes} 集，审核覆盖 ${input.reviewed} 集`,
  }
  const all = readAll()
  all[input.projectId] = [record, ...(all[input.projectId] ?? [])].slice(0, 24)
  writeAll(all)
  return record
}
