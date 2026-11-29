/** 剧本版本快照：只保存在当前项目，恢复历史版本时创建新快照，不销毁已有记录。 */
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
