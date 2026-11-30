import type { Row } from '../../mock/db'

/**
 * 角色档案的真实后端投影。
 *
 * 后端按 `appearance` 落库，页面卡片与画像消费 `look`；创建时页面提交的是 `look` 等展示字段，
 * 差异只在这一层收敛，页面与演示数据都无需改动。
 */
export function toCharacterRow(raw: Row): Row {
  const versionCount = Number(raw.version_count ?? 0)
  return {
    ...raw,
    id: String(raw.id ?? ''),
    project: String(raw.project ?? raw.project_id ?? ''),
    name: String(raw.name ?? ''),
    role: String(raw.role ?? ''),
    age: String(raw.age ?? ''),
    look: String(raw.look ?? raw.appearance ?? ''),
    costume: String(raw.costume ?? ''),
    goal: String(raw.goal ?? ''),
    status: String(raw.status ?? '草稿'),
    // 版本号只在后端返回过版本数时给出，没有版本就留空，不伪造 v1
    version: raw.version ?? (versionCount > 0 ? `v${versionCount}` : ''),
  }
}

/** 创建人物：页面字段转后端字段，只提交档案本身，不把展示态字段塞给后端。 */
export function toCharacterBody(payload: Row): Row {
  return {
    name: String(payload.name ?? '').trim(),
    role: String(payload.role ?? '').trim() || '配角',
    age: String(payload.age ?? '').trim(),
    appearance: String(payload.look ?? payload.appearance ?? '').trim(),
    costume: String(payload.costume ?? '').trim(),
    goal: String(payload.goal ?? '').trim(),
    status: String(payload.status ?? '草稿'),
  }
}
