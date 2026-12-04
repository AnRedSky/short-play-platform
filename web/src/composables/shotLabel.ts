/**
 * 镜头标签：分镜未挂场景时后端不返回场号，直接拼 `${scene}-${no}` 会把 undefined 铺到界面上。
 * 统一从这里出文案，保证任何数据现状下都能读出镜头编号。
 */
type Row = Record<string, unknown>

function text(value: unknown): string {
  return typeof value === 'string' ? value.trim() : value === 0 ? '0' : ''
}

/** 场号与镜头号合写；缺场号时只给镜头号，缺镜头号时只给场号，两者都缺回退为「镜头」。 */
export function shotLabel(shot: Row | null | undefined, fallback = '镜头'): string {
  if (!shot) return fallback
  const scene = text(shot.scene)
  const no = text(shot.no) || text(shot.shot)
  if (scene && no) return `${scene}-${no}`
  return scene || no || fallback
}

/** 单独取场号，用于「第 N 场」这类必须带场次的句式；没有场号时返回空串，由调用方决定怎么表述。 */
export function shotScene(shot: Row | null | undefined): string {
  return text(shot?.scene)
}
