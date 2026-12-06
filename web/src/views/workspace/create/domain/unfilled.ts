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
