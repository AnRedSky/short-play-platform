/**
 * S3·SCR-18：审核待处理项清单的页面口径。
 *
 * 后端给出的是带定位的原始清单，页面要的是「按类别分组、每条能点、点完能跳」的视图：
 * 未绑定人物、空场次、超时长三类各说一句话，条目上直接给出跳转位置，审核按钮按清单是否为空置灰。
 */
import type { Row } from '../../../../services/types.ts'

export type PendingCode = 'DIALOGUE_WITHOUT_SPEAKER' | 'EMPTY_SCENE' | 'OVER_DURATION'

export interface PendingItem {
  code: PendingCode
  level: string
  title: string
  detail: string
  target: {
    kind: string
    blockNumber?: number
    sceneNumber?: number
    sceneId?: string
    blockId?: string
    estimatedSeconds?: number
  }
}

export interface PendingGroup {
  code: PendingCode
  label: string
  items: PendingItem[]
}

export interface PendingView {
  groups: PendingGroup[]
  total: number
  blocking: boolean
  headline: string
}

const CODE_LABELS: Record<PendingCode, string> = {
  DIALOGUE_WITHOUT_SPEAKER: '未绑定人物',
  EMPTY_SCENE: '空场次',
  OVER_DURATION: '超时长',
}

const CODE_ORDER: PendingCode[] = ['DIALOGUE_WITHOUT_SPEAKER', 'EMPTY_SCENE', 'OVER_DURATION']

function readNumber(value: unknown): number | undefined {
  const num = Number(value)
  return Number.isFinite(num) && num > 0 ? num : undefined
}

function toItem(raw: Row): PendingItem {
  const target = (raw.target ?? {}) as Row
  return {
    code: String(raw.code ?? 'EMPTY_SCENE') as PendingCode,
    level: String(raw.level ?? '阻断'),
    title: String(raw.title ?? ''),
    detail: String(raw.detail ?? ''),
    target: {
      kind: String(target.kind ?? ''),
      blockNumber: readNumber(target.block_number),
      sceneNumber: readNumber(target.scene_number),
      sceneId: target.scene_id ? String(target.scene_id) : undefined,
      blockId: target.block_id ? String(target.block_id) : undefined,
      estimatedSeconds: readNumber(target.estimated_seconds),
    },
  }
}

/** 清单响应 → 分组视图；不是清单结构时按空处理，页面不会被脏数据打挂。 */
export function toPendingView(raw: unknown): PendingView {
  const data = (raw ?? {}) as Row
  const rows = Array.isArray(data.items) ? (data.items as Row[]) : []
  const items = rows.map(toItem)
  const groups = CODE_ORDER.map((code) => ({
    code,
    label: CODE_LABELS[code],
    items: items.filter((item) => item.code === code),
  })).filter((group) => group.items.length > 0)
  const total = items.length
  return {
    groups,
    total,
    blocking: total > 0,
    headline: total === 0 ? '没有待处理项，可以提交审核' : `还有 ${total} 项待处理，改完再提交审核`,
  }
}

/** 条目的跳转描述：先给场次，再给段落，页面据此滚动到对应格子。 */
export function jumpLabel(item: PendingItem): string {
  const { sceneNumber, blockNumber } = item.target
  if (sceneNumber && blockNumber) return `第 ${sceneNumber} 场 · 第 ${blockNumber} 段`
  if (sceneNumber) return `第 ${sceneNumber} 场`
  if (blockNumber) return `第 ${blockNumber} 段`
  return '整集'
}

/** 审核按钮口径：清单非空或清单还没拉到时都不放行。 */
export function canSubmitReview(view: PendingView | null): boolean {
  return Boolean(view) && view!.total === 0
}
