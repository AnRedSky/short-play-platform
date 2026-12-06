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

export interface DocFieldGaps {
  /** 地点没写的场次数。 */
  places: number
  /** 没标说话人的对白句数。 */
  speakers: number
  /** 有点名的场次：第 03 场 2 场缺地点、3 句未标说话人，按场列一句。 */
  scenes: string[]
}

/** 整集缺口汇总：审核与提交门禁判「能不能往下交」时用同一份统计。 */
export function docFieldGaps(doc: { scenes: ScriptScene[] } | null | undefined): DocFieldGaps {
  const scenes = doc?.scenes ?? []
  let places = 0
  let speakers = 0
  const named: string[] = []
  for (const scene of scenes) {
    const placeGap = isUnfilled(scene.location)
    const unlabelled = scene.blocks.filter(
      (block) => block.type === 'dialogue' && String(block.text ?? '').trim() && isUnfilled(block.speaker),
    ).length
    if (placeGap) places += 1
    speakers += unlabelled
    if (placeGap || unlabelled) {
      const parts: string[] = []
      if (placeGap) parts.push('缺地点')
      if (unlabelled) parts.push(`${unlabelled} 句未标说话人`)
      named.push(`第 ${scene.no} 场 ${parts.join('、')}`)
    }
  }
  return { places, speakers, scenes: named }
}

/** 一句话说清整集缺口，没有缺口时返回空串。 */
export function describeDocGaps(gaps: DocFieldGaps): string {
  if (!gaps.places && !gaps.speakers) return ''
  const parts: string[] = []
  if (gaps.places) parts.push(`${gaps.places} 场缺地点`)
  if (gaps.speakers) parts.push(`${gaps.speakers} 句未标说话人`)
  const head = parts.join('、')
  const named = gaps.scenes.slice(0, 3).join('；')
  return gaps.scenes.length > 3 ? `${head}（${named} 等）` : `${head}（${named}）`
}
