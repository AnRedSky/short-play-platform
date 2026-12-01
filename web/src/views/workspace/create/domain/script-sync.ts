/**
 * S3·SCR-16：正文保存的并发协作口径。
 *
 * 两人同时改一集正文时，后保存的人不该把别人刚写好的段落冲掉。页面在保存前给每段带上
 * 「基于第几段、第几个修订号」，服务端据此做三方合并；真正撞到同一段时返回冲突清单，
 * 这里负责把清单翻成用户看得懂的提示，并把合并结果说清楚。
 */
import type { ScriptBlockType } from './episode-script'

export type ApiBlockType = '动作' | '对白' | '旁白' | '转场' | '说明'

const TYPE_TO_API: Record<ScriptBlockType, ApiBlockType> = {
  action: '动作',
  behavior: '动作',
  dialogue: '对白',
  narration: '旁白',
  context: '说明',
  transition: '转场',
}

const API_TO_TYPE: Record<ApiBlockType, ScriptBlockType> = {
  动作: 'action',
  对白: 'dialogue',
  旁白: 'narration',
  说明: 'context',
  转场: 'transition',
}

export interface LocalBlock {
  id: string
  type: ScriptBlockType
  speaker: string
  text: string
}

/** 上次载入或保存时记下的段落位置，保存时原样回传，服务端据此判断「这一段谁动过」。 */
export interface BlockBaseline {
  blockNumber: number
  revision: number
  blockId: string
}

export interface SaveBlockPayload {
  blockType: ApiBlockType
  speaker: string
  content: string
  baseBlockNumber?: number
  baseRevision?: number
}

export interface BlockConflict {
  blockNumber: number
  reason: string
}

export interface ConflictReport {
  headline: string
  baseVersion: number
  latestVersion: number
  blocks: BlockConflict[]
  detail: string
}

export interface MergeMeta {
  merged: boolean
  basedOn: number
  latestVersion: number
  blocks: number
}

export function toApiBlockType(type: ScriptBlockType): ApiBlockType {
  return TYPE_TO_API[type] ?? '动作'
}

export function fromApiBlockType(type: string): ScriptBlockType {
  return API_TO_TYPE[type as ApiBlockType] ?? 'action'
}

/** 本地段落 → 保存载荷：有基准的带基准，新加的段不带，服务端按追加处理。 */
export function toSavePayload(
  blocks: LocalBlock[],
  baseline: Record<string, BlockBaseline>,
): SaveBlockPayload[] {
  return blocks
    .filter((block) => block.text.trim().length > 0)
    .map((block) => {
      const payload: SaveBlockPayload = {
        blockType: toApiBlockType(block.type),
        speaker: block.speaker.trim(),
        content: block.text.trim(),
      }
      const mark = baseline[block.id]
      if (mark && mark.blockNumber > 0) {
        payload.baseBlockNumber = mark.blockNumber
        payload.baseRevision = mark.revision
      }
      return payload
    })
}

/** 服务端读回的段落 → 本地段落 + 新的基准位置，供下一次保存回传。 */
export function fromServerBlocks(
  rows: Array<{
    id: string
    block_number: number
    block_type: string
    speaker: string
    content: string
    revision: number
  }>,
): { blocks: LocalBlock[]; baseline: Record<string, BlockBaseline> } {
  const baseline: Record<string, BlockBaseline> = {}
  const blocks = rows.map((row) => {
    baseline[row.id] = {
      blockNumber: row.block_number,
      revision: row.revision,
      blockId: row.id,
    }
    return {
      id: row.id,
      type: fromApiBlockType(row.block_type),
      speaker: row.speaker,
      text: row.content,
    } satisfies LocalBlock
  })
  return { blocks, baseline }
}

function readNumber(value: unknown, fallback = 0): number {
  const num = Number(value)
  return Number.isFinite(num) ? num : fallback
}

export function readMergeMeta(value: unknown): MergeMeta {
  const raw = (value ?? {}) as Record<string, unknown>
  return {
    merged: raw.merged === true,
    basedOn: readNumber(raw.basedOn),
    latestVersion: readNumber(raw.latestVersion),
    blocks: readNumber(raw.blocks),
  }
}

/** 保存成功后的提示：合并过就明说，避免用户以为自己的提交只是覆盖了一层。 */
export function describeMerge(meta: MergeMeta): string {
  if (meta.merged) {
    return `已保存为第 ${meta.latestVersion + 1} 版，并合入第 ${meta.latestVersion} 版的同事改动`
  }
  return `已保存为第 ${meta.latestVersion} 版`
}

/** 解析冲突响应；不是冲突类错误就返回空，调用方照常走别的错误提示。 */
export function parseBlockConflict(error: unknown): ConflictReport | null {
  const raw = (error ?? {}) as Record<string, unknown>
  const code = String(raw.code ?? '')
  if (code !== 'SCRIPT_BLOCK_CONFLICT') return null
  const details = (raw.details ?? {}) as Record<string, unknown>
  const rows = Array.isArray(details.blocks) ? details.blocks : []
  const blocks: BlockConflict[] = rows.map((row) => {
    const item = (row ?? {}) as Record<string, unknown>
    return {
      blockNumber: readNumber(item.block_number),
      reason: String(item.reason ?? '该段已被改动'),
    }
  })
  const baseVersion = readNumber(details.base_version)
  const latestVersion = readNumber(details.latest_version)
  return {
    headline: '正文有段落被同事改过，未保存',
    baseVersion,
    latestVersion,
    blocks,
    detail: conflictDetail(blocks, latestVersion),
  }
}

function conflictDetail(blocks: BlockConflict[], latestVersion: number): string {
  if (!blocks.length) return '请刷新正文后重试。'
  const lines = blocks.map((row) => `第 ${row.blockNumber} 段：${row.reason}`)
  return `${lines.join('；')}。最新已到第 ${latestVersion} 版，刷新后可看到同事的改动。`
}
