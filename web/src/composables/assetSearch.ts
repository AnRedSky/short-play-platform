import type { Row } from '../services/types.ts'

/**
 * 跨项目素材的口径文案。
 *
 * 检索结果要能一眼看出「覆盖了多少项目、总共多少条」；复用按钮要能区分
 * 「已属于当前项目」「可复用」和「缺权限」，避免同一句「复用」在不同状态下误导人。
 */
export function crossScopeSummary(result: Row | undefined): string {
  const total = Number(result?.total ?? 0)
  const projects = Number(result?.scopeProjectCount ?? 0)
  if (total <= 0) return '没有匹配的素材'
  const suffix = result?.favoritesOnly ? '（只看收藏）' : ''
  return `共 ${total} 条素材，覆盖 ${projects} 个项目${suffix}`
}

export interface ReuseAction {
  label: string
  disabled: boolean
  hint: string
}

export function reuseAction(row: Row, currentProjectId: string): ReuseAction {
  const ownerId = String(row.projectId ?? row.project ?? '')
  if (ownerId && ownerId === currentProjectId) {
    return {
      label: '已属于当前项目',
      disabled: true,
      hint: '这条素材就在当前项目里，可直接使用，无需复用。',
    }
  }
  const owner = String(row.ownerName ?? '') || '其他项目'
  return {
    label: '复用到当前项目',
    disabled: false,
    hint: `将引用「${owner}」的素材：只建引用，不复制文件，存储与质检仍留在源项目。`,
  }
}

/** 本项目复用清单：把引用条目摊平成页面行，缺失的源素材单独点名。 */
export function toReuseRows(data: Row | undefined): Row[] {
  const items = Array.isArray(data?.items) ? (data.items as Row[]) : []
  return items.map((item) => {
    const asset = (item.asset ?? {}) as Row
    const owner = (item.owner_project ?? {}) as Row
    const missing = Boolean(item.missing)
    return {
      referenceId: String(item.reference_id ?? ''),
      name: missing ? '（源素材已缺失）' : String(asset.title ?? '') || '未命名素材',
      code: missing ? '' : String(asset.code ?? ''),
      ownerName: String(owner.name ?? '') || '—',
      missing,
      note: String(item.note ?? ''),
    }
  })
}
