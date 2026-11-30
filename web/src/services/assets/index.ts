import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { projectRef } from '../projects/registry'
import { toAssetReferenceRow, toAssetRow, toKindLabels } from './contract'

/** 素材分类字典一年内不会变，取一次缓存；失败时退回内置标签，不阻断列表。 */
let kindLabelsCache: Promise<Record<string, string>> | null = null

/** 资产域：素材分类字典、项目素材库、引用关系与入库登记 */
export const assetApi = {
  /** 分类字典：种类、来源、状态、质检与授权口径由后端下发。 */
  catalog: () => http.get<Row>('/assets/catalog'),
  list: async (project: string, limit = 100) => {
    const page = await http.list<Row>(
      isMockMode ? '/assets' : `/projects/${projectRef(project)}/assets`,
      isMockMode ? { project, limit } : { page_size: limit },
    )
    if (isMockMode) return page
    if (!kindLabelsCache) {
      kindLabelsCache = assetApi
        .catalog()
        .then((catalog) => toKindLabels(catalog))
        .catch(() => toKindLabels(null))
    }
    const labels = await kindLabelsCache
    return { ...page, rows: page.rows.map((row) => toAssetRow(row, labels)) }
  },
  references: async (id: string) => {
    const data = await http.get<Row[] | { items?: Row[] }>(`/assets/${encodeURIComponent(id)}/references`)
    const rows = Array.isArray(data) ? data : data.items ?? []
    return isMockMode ? rows : rows.map(toAssetReferenceRow)
  },
  create: (payload: Record<string, unknown>) => http.post<Row>('/assets', payload),
  /** 真实后端的素材入库是项目级文件上传；演示模式没有文件体，拒绝伪造成功。 */
  upload: async (project: string, file: File, options: { title?: string; episodeNumber?: number } = {}) => {
    if (isMockMode) throw new Error('演示模式不支持真实文件上传，请切换真实数据后登记素材')
    const form = new FormData()
    form.append('file', file)
    if (options.title) form.append('title', options.title)
    if (options.episodeNumber) form.append('episode_number', String(options.episodeNumber))
    return http.postForm<Row>(`/projects/${projectRef(project)}/assets`, form)
  },
}
