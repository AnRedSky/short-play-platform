/**
 * S3·SCR-14（增量）：工作台正文读写切换与双写过渡。
 *
 * 正文以服务端为准：读优先取远端段落，取不到再退回本地副本；写成功即按回执重建基准，
 * 写失败一律保留本地草稿——冲突时用户的字不能丢，等刷新后由用户决定怎么并。
 * 双写开关用于过渡期：开关打开时远端成功后再留一份本地副本，关掉就完全以远端为准。
 */
import { parseBlockConflict, type ConflictReport, type BlockBaseline, type LocalBlock, type MergeMeta, readMergeMeta, toSavePayload } from './script-sync'

export interface ServerBlockRow {
  id: string
  block_number: number
  block_type: string
  speaker: string
  content: string
  revision: number
}

export interface ServerSaveData {
  version?: { id: string; version_number?: number }
  blocks?: ServerBlockRow[]
  merge?: unknown
}

export interface ScriptRemoteDeps {
  loadBlocks: (versionId: string) => Promise<ServerBlockRow[]>
  saveBlocks: (versionId: string, payload: Record<string, unknown>) => Promise<unknown>
  storage?: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
}

export interface ScriptDraft {
  blocks: LocalBlock[]
  baseline: Record<string, BlockBaseline>
  savedAt: string
}

export interface ReadResult {
  source: 'remote' | 'local' | 'empty'
  draft: ScriptDraft
  error: string
}

export interface SaveResult {
  ok: boolean
  draft: ScriptDraft
  merge: MergeMeta
  conflict: ConflictReport | null
  message: string
}

const DRAFT_PREFIX = 'sp_script_remote_draft_v1:'
const CONFLICT_PREFIX = 'sp_script_conflict_v1:'

function storageOf(deps: ScriptRemoteDeps): Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> | null {
  if (deps.storage) return deps.storage
  return typeof localStorage === 'undefined' ? null : localStorage
}

function draftKey(versionId: string): string {
  return `${DRAFT_PREFIX}${versionId}`
}

function conflictKey(versionId: string): string {
  return `${CONFLICT_PREFIX}${versionId}`
}

function emptyDraft(): ScriptDraft {
  return { blocks: [], baseline: {}, savedAt: '' }
}

function readDraft(deps: ScriptRemoteDeps, versionId: string): ScriptDraft {
  const storage = storageOf(deps)
  if (!storage) return emptyDraft()
  try {
    const raw = storage.getItem(draftKey(versionId))
    if (!raw) return emptyDraft()
    const parsed = JSON.parse(raw) as Partial<ScriptDraft>
    return {
      blocks: Array.isArray(parsed.blocks) ? (parsed.blocks as LocalBlock[]) : [],
      baseline: (parsed.baseline ?? {}) as Record<string, BlockBaseline>,
      savedAt: String(parsed.savedAt ?? ''),
    }
  } catch {
    return emptyDraft()
  }
}

/** 把远端段落翻成本地视图并重建基准；写穿本地副本由调用方的双写开关决定。 */
function draftFromRows(
  rows: ServerBlockRow[],
  toLocal: (rows: ServerBlockRow[]) => { blocks: LocalBlock[]; baseline: Record<string, BlockBaseline> },
): ScriptDraft {
  const { blocks, baseline } = toLocal(rows)
  return { blocks, baseline, savedAt: new Date().toISOString() }
}

export interface ScriptRemoteOptions {
  /** 过渡期双写：远端成功后仍留一份本地副本；关掉即完全以远端为准。 */
  mirrorToLocal?: boolean
  toLocal: (rows: ServerBlockRow[]) => {
    blocks: LocalBlock[]
    baseline: Record<string, BlockBaseline>
  }
}

/**
 * 读正文：远端优先；远端不可用退回本地副本，并把失败原因带回页面，
 * 页面据此显示「当前为本地草稿，未与服务器同步」而不是假装成功。
 */
export async function readScript(
  versionId: string,
  deps: ScriptRemoteDeps,
  options: ScriptRemoteOptions,
): Promise<ReadResult> {
  try {
    const rows = await deps.loadBlocks(versionId)
    const draft = draftFromRows(rows, options.toLocal)
    if (options.mirrorToLocal !== false) {
      const storage = storageOf(deps)
      if (storage) {
        storage.setItem(draftKey(versionId), JSON.stringify(draft))
      }
    }
    const storage = storageOf(deps)
    if (storage) storage.removeItem(conflictKey(versionId))
    return { source: 'remote', draft, error: '' }
  } catch (error) {
    const cached = readDraft(deps, versionId)
    const message = error instanceof Error ? error.message : '正文读取失败'
    return {
      source: cached.blocks.length ? 'local' : 'empty',
      draft: cached,
      error: message,
    }
  }
}

/**
 * 写正文：整版提交。成功按回执重建基准并清掉冲突草稿；冲突则把用户这一版留在本地，
 * 返回冲突清单让页面弹出确认，绝不静默丢弃。
 */
export async function saveScript(
  versionId: string,
  draft: ScriptDraft,
  deps: ScriptRemoteDeps,
  options: ScriptRemoteOptions,
): Promise<SaveResult> {
  const payload = toSavePayload(draft.blocks, draft.baseline)
  if (!payload.length) {
    return {
      ok: false,
      draft,
      merge: readMergeMeta(undefined),
      conflict: null,
      message: '正文还是空的，先写一段再保存',
    }
  }
  try {
    const raw = await deps.saveBlocks(versionId, { blocks: payload })
    const data = (raw ?? {}) as ServerSaveData
    const merge = readMergeMeta(data.merge)
    const next = data.blocks?.length ? draftFromRows(data.blocks, options.toLocal) : draft
    const storage = storageOf(deps)
    if (storage) {
      if (options.mirrorToLocal !== false) {
        storage.setItem(draftKey(versionId), JSON.stringify(next))
      } else {
        storage.removeItem(draftKey(versionId))
      }
      storage.removeItem(conflictKey(versionId))
    }
    return { ok: true, draft: next, merge, conflict: null, message: '' }
  } catch (error) {
    const conflict = parseBlockConflict(errorBody(error))
    const storage = storageOf(deps)
    if (storage) storage.setItem(conflictKey(versionId), JSON.stringify(draft))
    return {
      ok: false,
      draft,
      merge: readMergeMeta(undefined),
      conflict,
      message: conflict ? conflict.detail : error instanceof Error ? error.message : '正文保存失败',
    }
  }
}

/** 冲突期间留下的本版草稿：刷新后仍能取回，交给用户确认是否覆盖。 */
export function readConflictDraft(deps: ScriptRemoteDeps, versionId: string): ScriptDraft | null {
  const storage = storageOf(deps)
  if (!storage) return null
  try {
    const raw = storage.getItem(conflictKey(versionId))
    return raw ? (JSON.parse(raw) as ScriptDraft) : null
  } catch {
    return null
  }
}

function errorBody(error: unknown): unknown {
  const raw = (error ?? {}) as Record<string, unknown>
  if (raw.code) return raw
  const detail = raw.detail ?? raw.body ?? raw.payload
  return detail ?? raw
}
