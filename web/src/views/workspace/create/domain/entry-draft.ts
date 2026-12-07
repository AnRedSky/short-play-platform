/**
 * 创作入口草稿：只存「从零开始」表单，不存正文。
 *
 * 入口原来只有一个组件内状态，刷新、切步骤或误点侧栏就清空；长梗概粘贴成本高，
 * 这里按「账号 + 项目」落本地，提交成功后清掉，避免草稿与已写入内容重复。
 */

import type { NovelCastProfile, NovelRelationProfile } from './novel-analysis'

export type EntryMethod = 'original' | 'adapt'

export interface EntryDraft {
  method: EntryMethod
  oneLine: string
  synopsis: string
  genre: string
  episodes: string
  updatedAt: string
}

/** 入口校验通过后交给画布的完整起点；导入时附带故事分析、人物、关系、集纲建议与来源信息。 */
export interface EntryStartPayload {
  method: EntryMethod
  oneLine: string
  synopsis: string
  theme: string
  targetEpisodes: number
  /** 创作分析写出的故事方案七项、关键事件与创作规划，原创入口不传。 */
  story?: Record<string, string>
  /** 从导入文本识别的人物档案，交由页面建立正式人物。 */
  cast?: NovelCastProfile[]
  /** 从称谓与同场关系推断的人物关系。 */
  relationRows?: NovelRelationProfile[]
  boardItems?: string
  importMeta?: string
  analysisSummary?: string
  goStep: 'story' | 'episode'
}

const STORAGE_KEY = 'sp_entry_draft_v1'
const MAX_TEXT = 20000

function storageKey(userId: string, projectId: string) {
  return `${STORAGE_KEY}:${userId || 'anonymous'}:${projectId}`
}

function clean(value: unknown, limit = MAX_TEXT) {
  return String(value ?? '').slice(0, limit)
}

function normalize(input: unknown): EntryDraft | null {
  if (!input || typeof input !== 'object') return null
  const row = input as Record<string, unknown>
  const method = row.method === 'adapt' ? 'adapt' : row.method === 'original' ? 'original' : null
  if (!method) return null
  const episodes = clean(row.episodes, 3).replace(/[^\d]/g, '')
  return {
    method,
    oneLine: clean(row.oneLine, 400),
    synopsis: clean(row.synopsis, MAX_TEXT),
    genre: clean(row.genre, 80),
    episodes: episodes || '4',
    updatedAt: clean(row.updatedAt, 40),
  }
}

export function readEntryDraft(userId: string, projectId: string): EntryDraft | null {
  if (!projectId) return null
  try {
    const raw = localStorage.getItem(storageKey(userId, projectId))
    if (!raw) return null
    return normalize(JSON.parse(raw))
  } catch {
    return null
  }
}

export function saveEntryDraft(userId: string, projectId: string, draft: EntryDraft): void {
  if (!projectId) return
  try {
    const payload = normalize({ ...draft, updatedAt: draft.updatedAt || new Date().toISOString() })
    if (!payload) return
    localStorage.setItem(storageKey(userId, projectId), JSON.stringify(payload))
  } catch {
    // 本地存储不可用（隐私模式、配额满）时静默降级，入口仍可正常提交。
  }
}

export function clearEntryDraft(userId: string, projectId: string): void {
  if (!projectId) return
  try {
    localStorage.removeItem(storageKey(userId, projectId))
  } catch {
    // 忽略清理失败：草稿残留不影响提交，下次进入仍可手动清空。
  }
}
