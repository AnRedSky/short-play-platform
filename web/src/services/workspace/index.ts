import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { videoApi } from '../video'
import { toHomeSummary } from './contract'

/** 工作台域：首页聚合、助手动作、成本与通知 */
export const workspaceApi = {
  home: async () => toHomeSummary(await http.get<Record<string, unknown>>('/workspace/home')),
  costSummary: () => http.get<Row>('/costs/summary'),
  notifications: (limit = 50, project?: string) => http.list<Row>('/notifications', project ? { limit, project } : { limit }),
  markNotificationRead: (id: string) => http.post(`/notifications/${id}/read`),
  markAllNotificationsRead: () => http.post('/notifications/read-all'),
  /** 助手发起的生成任务与视频页共用同一入口，避免第二套载荷拼装。 */
  createTask: (payload: Record<string, unknown>) => videoApi.createTask(payload),
}
