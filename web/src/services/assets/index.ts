import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { projectRef } from '../projects/registry'
import { toAssetReferenceRow, toAssetRow } from './contract'

/** 资产域：项目素材库、引用关系与入库登记 */
export const assetApi = {
  list: async (project: string, limit = 100) => {
    const page = await http.list<Row>(
      isMockMode ? '/assets' : `/projects/${projectRef(project)}/assets`,
      isMockMode ? { project, limit } : { page_size: limit },
    )
    return isMockMode ? page : { ...page, rows: page.rows.map(toAssetRow) }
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
