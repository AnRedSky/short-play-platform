import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { projectRef } from '../projects/registry'
import { qualityApi } from '../quality'
import { toDeliveryBody, toEpisodeRow, toFinalReviewBody } from './contract'

/** 后期域：时间线、单集输出、终审、交付 */
export const postApi = {
  timelines: (project: string, limit = 40) =>
    http.list<Row>(
      isMockMode ? '/timelines' : `/projects/${projectRef(project)}/timelines`,
      isMockMode ? { project, limit } : { page_size: limit },
    ),
  tracks: () => http.list<Row>('/tracks'),
  episodes: async (project: string, limit = 40) => {
    const page = await http.list<Row>(
      isMockMode ? '/episodes' : `/projects/${projectRef(project)}/episodes`,
      isMockMode ? { project, limit } : { page_size: limit },
    )
    return isMockMode ? page : { ...page, rows: page.rows.map(toEpisodeRow) }
  },
  outputEpisode: (project: string, no: string, refs?: { timelineId: string; assetId: string; note?: string }) => {
    if (!refs && !isMockMode) throw new Error('真实模式输出必须绑定时间线记录与成片素材')
    return http.post(`/projects/${projectRef(project)}/episodes/${no}/outputs`, {
      timeline_version_id: refs?.timelineId,
      asset_id: refs?.assetId,
      note: refs?.note ?? '',
    })
  },
  /** 批量输出：一次提交多集，由后端按集配对时间线与成片素材并逐集回执。 */
  outputEpisodes: (project: string, episodes: string[], note = '') =>
    http.post<Row>(`/projects/${projectRef(project)}/episodes/outputs/batch`, {
      items: episodes.map((no) => ({ episode_number: Number(no) })),
      note,
    }),
  rebuildTimeline: (version: string, project: string) => http.post(`/timelines/${encodeURIComponent(version)}/rebuild`, { project }),
  /** 质检执行统一走质检域，避免同一能力出现两份请求口径。 */
  runQuality: (payload: Record<string, unknown>) => qualityApi.run(payload),
  /** 终审记录在真实后端按项目归属，避免跨项目读到别人的审核。 */
  reviews: (project: string) =>
    http.list<Row>(
      isMockMode ? '/reviews' : `/projects/${projectRef(project)}/reviews`,
      isMockMode ? { project } : {},
    ),
  createReview: (payload: Row) =>
    http.post<Row>(
      isMockMode ? '/reviews' : `/projects/${projectRef(String(payload.project ?? ''))}/reviews`,
      isMockMode ? payload : toFinalReviewBody(payload),
    ),
  deliveries: (project?: string) => http.list<Row>('/deliveries', project ? { project } : {}),
  /** 交付清单由后端按项目实时计算，前端不再本地拼装检查项。 */
  deliveryChecklist: (project: string) =>
    http.list<Row>(
      isMockMode ? '/delivery-checklist' : `/projects/${projectRef(project)}/delivery-checklist`,
    ),
  createDelivery: (payload: Row) =>
    http.post<Row>(
      isMockMode ? '/deliveries' : `/projects/${projectRef(String(payload.project ?? ''))}/deliveries`,
      isMockMode ? payload : toDeliveryBody(payload),
    ),
}
