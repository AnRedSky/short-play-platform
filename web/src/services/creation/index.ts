import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { projectRef } from '../projects/registry'
import { toCharacterBody, toCharacterRow } from './contract'

/**
 * 创意与剧本域：创意简报、剧本、审核与人物档案。
 *
 * 只保留页面实际在跑的入口；剧本列表、版本差异、小说改编等能力后端尚未提供，
 * 等接口落地时随功能一并加回，避免继续维护一批无人调用的假契约。
 */
export const creationApi = {
  createBrief: (payload: Record<string, unknown>) => http.post<Row>('/briefs', payload),
  generateCreativePlans: (payload: Record<string, unknown>) => http.post<Row[]>('/creative-plans/generate', payload),
  selectCreativePlan: (id: string, project: string) => http.post<Row>(`/creative-plans/${id}/select`, { project }),
  createBlankScript: (payload: Record<string, unknown>) => http.post<Row>('/scripts/blank', payload),
  reviews: (project: string) => http.list<Row>('/reviews', { project }),
  reviewScript: (scriptId: string, payload: Record<string, unknown>) => http.post(`/scripts/${scriptId}/review`, payload),
  /** 人物档案挂在项目下：创建后由后端回传档案字段，页面不用自己补。 */
  createCharacter: async (payload: Record<string, unknown>) => {
    if (isMockMode) return http.post<Row>('/characters', payload)
    const created = await http.post<Row>(
      `/projects/${projectRef(String(payload.project ?? ''))}/characters`,
      toCharacterBody(payload),
    )
    return toCharacterRow(created)
  },
  deleteCharacter: (id: string) =>
    http.del(isMockMode ? `/characters/${id}` : `/characters/${encodeURIComponent(id)}`),
}
