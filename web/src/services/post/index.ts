import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { projectRef } from '../projects/registry'

/** 后期域：时间线、单集输出、终审、交付 */
export const postApi = {
  timelines: (project: string, limit = 40) => http.list<Row>('/timelines', { project, limit }),
  tracks: () => http.list<Row>('/tracks'),
  episodes: (project: string, limit = 40) => http.list<Row>('/episodes', { project, limit }),
  outputEpisode: (project: string, no: string) => http.post(`/episodes/${no}/output`, { project }),
  rebuildTimeline: (version: string, project: string) => http.post(`/timelines/${encodeURIComponent(version)}/rebuild`, { project }),
  runQuality: (payload: Record<string, unknown>) => http.post('/quality/run', payload),
  /** 终审记录在真实后端按项目归属，避免跨项目读到别人的审核。 */
  reviews: (project: string) =>
    isMockMode
      ? http.list<Row>('/reviews', { project })
      : http.list<Row>(`/projects/${projectRef(project)}/reviews`),
  createReview: (payload: Record<string, unknown>) => http.post('/reviews', payload),
  deliveries: (project?: string) => http.list<Row>('/deliveries', project ? { project } : {}),
  /** 交付清单由后端按项目实时计算，前端不再本地拼装检查项。 */
  deliveryChecklist: (project: string) =>
    http.list<Row>(
      isMockMode ? '/delivery-checklist' : `/projects/${projectRef(project)}/delivery-checklist`,
    ),
  createDelivery: (payload: Record<string, unknown>) => http.post('/deliveries', payload),
}
