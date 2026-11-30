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
}
