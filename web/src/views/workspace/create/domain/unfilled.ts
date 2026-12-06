/** 正文里的占位值与缺口：导入时自动填的「未标注场景」「未标注说话人」不是真内容，逐处标出来。 */
import type { ScriptScene } from './episode-script'

/** 导入与兜底用的占位名。生产需求提取、场次标记与门禁都用这一份，避免各写一套。 */
export const PLACEHOLDER_FIELDS = new Set([
  '未标注场景',
  '未标注地点',
  '未标注说话人',
  '未标注',
  '待定',
  '待补',
  '未知',
])

/** 空值与占位值同样算「没写」。 */
export function isUnfilled(value: unknown): boolean {
  const text = String(value ?? '').trim()
  return !text || PLACEHOLDER_FIELDS.has(text)
}

/** 这一场缺什么：地点没写、有对白却没标说话人。返回可直接显示的短句。 */
export function sceneFieldGaps(scene: ScriptScene | null | undefined): string[] {
  if (!scene) return []
  const gaps: string[] = []
  if (isUnfilled(scene.location)) gaps.push('地点未写')
  const unlabelled = scene.blocks.filter(
    (block) => block.type === 'dialogue' && String(block.text ?? '').trim() && isUnfilled(block.speaker),
  ).length
  if (unlabelled) gaps.push(`${unlabelled} 句未标说话人`)
  return gaps
}

/** 一处缺口落在哪儿：够用来跳到那一集、那一场、那一段。 */
export interface GapSpot {
  ep: number
  sceneId: string
  no: string
  /** 有对白没标说话人时指向第一句，方便跳到那一段。 */
  blockId?: string
  /** 这一场缺什么，例如「缺地点、2 句未标说话人」。 */
  label: string
}

export interface DocFieldGaps {
  /** 地点没写的场次数。 */
  places: number
  /** 没标说话人的对白句数。 */
  speakers: number
  /** 逐场缺口，按场次顺序；点击可定位。 */
  items: GapSpot[]
}

/** 整集缺口汇总：审核与提交门禁判「能不能往下交」时用同一份统计。 */
export function docFieldGaps(doc: { scenes: ScriptScene[] } | null | undefined, ep = 0): DocFieldGaps {
  const scenes = doc?.scenes ?? []
  let places = 0
  let speakers = 0
  const items: GapSpot[] = []
  for (const scene of scenes) {
    const placeGap = isUnfilled(scene.location)
    const unlabelledBlocks = scene.blocks.filter(
      (block) => block.type === 'dialogue' && String(block.text ?? '').trim() && isUnfilled(block.speaker),
    )
    if (placeGap) places += 1
    speakers += unlabelledBlocks.length
    if (placeGap || unlabelledBlocks.length) {
      const parts: string[] = []
      if (placeGap) parts.push('缺地点')
      if (unlabelledBlocks.length) parts.push(`${unlabelledBlocks.length} 句未标说话人`)
      items.push({ ep, sceneId: scene.id, no: scene.no, blockId: unlabelledBlocks[0]?.id, label: parts.join('、') })
    }
  }
  return { places, speakers, items }
}

/** 一句话说清整集缺口，没有缺口时返回空串。 */
export function describeDocGaps(gaps: DocFieldGaps): string {
  if (!gaps.places && !gaps.speakers) return ''
  const parts: string[] = []
  if (gaps.places) parts.push(`${gaps.places} 场缺地点`)
  if (gaps.speakers) parts.push(`${gaps.speakers} 句未标说话人`)
  const head = parts.join('、')
  const named = gaps.items.slice(0, 3).map((item) => `第 ${item.no} 场 ${item.label}`).join('；')
  return gaps.items.length > 3 ? `${head}（${named} 等）` : `${head}（${named}）`
}
