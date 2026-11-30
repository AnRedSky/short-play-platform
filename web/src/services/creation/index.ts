import { http } from '../../api/client'
import type { Row } from '../../mock/db'

/**
 * 创意与剧本域：创意简报、剧本、审核。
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
  createCharacter: (payload: Record<string, unknown>) => http.post<Row>('/characters', payload),
  deleteCharacter: (id: string) => http.del(`/characters/${id}`),
}
