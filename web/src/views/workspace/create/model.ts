/** 剧本工作台的本地数据层：一个项目一份工作区，只保存结构化内容。 */
export type ContentSection = Record<string, string>
export type ContentStore = Record<string, ContentSection>

export interface ScriptWorkspaceState {
  version: 2
  projectId: string
  content: ContentStore
  updatedAt: string
}

const WORKSPACE_KEY = 'sp_script_workspace_v2'
const LEGACY_CONTENT_KEY = 'sp_create_content_v1'
const OBSOLETE_KEYS = [
  'sp_create_templates_v1',
  // 入口与二级方式已经下线，历史缓存一并清掉。
  'sp_create_entries_v1',
  'sp_create_entry_choices_v1',
]

function readJson<T>(key: string, fallback: T): T {
  if (typeof localStorage === 'undefined') return fallback
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return fallback
    return JSON.parse(raw) as T
  } catch {
    return fallback
  }
}

function writeJson(key: string, value: unknown) {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(key, JSON.stringify(value))
}

function allWorkspaces(): Record<string, ScriptWorkspaceState> {
  return readJson<Record<string, ScriptWorkspaceState>>(WORKSPACE_KEY, {})
}

/** 读取当前项目工作区；旧版内容缓存只在首次读取时迁移一次。 */
export function loadWorkspace(projectId: string): ScriptWorkspaceState | null {
  if (!projectId) return null
  const stored = allWorkspaces()[projectId]
  if (stored?.version === 2 && stored.content) {
    return { version: 2, projectId, content: stored.content, updatedAt: stored.updatedAt }
  }

  const content = readJson<Record<string, ContentStore>>(LEGACY_CONTENT_KEY, {})[projectId]
  const state: ScriptWorkspaceState = {
    version: 2,
    projectId,
    content: content ?? {},
    updatedAt: new Date().toISOString(),
  }
  if (content) saveWorkspace(state)
  clearLegacyKeys()
  return content ? state : null
}

export function saveWorkspace(state: Omit<ScriptWorkspaceState, 'version' | 'updatedAt'>): ScriptWorkspaceState {
  const next: ScriptWorkspaceState = {
    version: 2,
    projectId: state.projectId,
    content: state.content,
    updatedAt: new Date().toISOString(),
  }
  const all = allWorkspaces()
  all[state.projectId] = next
  writeJson(WORKSPACE_KEY, all)
  return next
}

/** 清掉已经无人读取的旧缓存，避免同一份数据长期存在两套。 */
export function clearLegacyKeys() {
  if (typeof localStorage === 'undefined') return
  for (const key of [LEGACY_CONTENT_KEY, ...OBSOLETE_KEYS]) {
    localStorage.removeItem(key)
  }
}

export function readSection(content: ContentStore, key: string): ContentSection {
  return content[key] ?? {}
}

export function writeSection(content: ContentStore, key: string, patch: ContentSection): ContentStore {
  const next = { ...content, [key]: { ...(content[key] ?? {}), ...patch } }
  return next
}

/** 用版本文本字段承载列表，避免再引入一套与项目数据脱节的表结构。 */
export function readLines(content: ContentStore, key: string): string[] {
  return String(content[key]?.items ?? '')
    .split('\n')
    .map((row) => row.trim())
    .filter(Boolean)
}

export function writeLines(content: ContentStore, key: string, list: string[]): ContentStore {
  return writeSection(content, key, { items: list.join('\n') })
}
