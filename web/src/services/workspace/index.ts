import { http } from '../../api/client'
import type { Row } from '../types.ts'
import { videoApi } from '../video'
import { toHomeSummary } from './contract'

/** 工作区内容快照：故事、集纲、正文等结构化字段整份存在项目下。 */
export interface WorkspaceContentSnapshot {
  content: Record<string, Record<string, string>> | null
  revision: number
  entry: string
  choice: string
  updatedAt: string | null
  updatedBy: string | null
}

/** 工作台域：首页聚合、助手动作、成本与通知 */
export const workspaceApi = {
  home: async () => toHomeSummary(await http.get<Record<string, unknown>>('/workspace/home')),
  costSummary: () => http.get<Row>('/costs/summary'),
  notifications: (limit = 50, project?: string) => http.list<Row>('/notifications', project ? { limit, project } : { limit }),
  markNotificationRead: (id: string) => http.post(`/notifications/${id}/read`),
  markAllNotificationsRead: () => http.post('/notifications/read-all'),
  /** 助手发起的生成任务与视频页共用同一入口，避免第二套载荷拼装。 */
  createTask: (payload: Record<string, unknown>) => videoApi.createTask(payload),
  /** 读项目的工作区内容快照：没有记录时 content 为 null，页面继续用本地那份。 */
  readContent: (projectId: string) =>
    http.get<WorkspaceContentSnapshot>(`/projects/${encodeURIComponent(projectId)}/workspace-content`),
  /** 整份写回：带 baseRevision 时服务端做乐观并发，被抢先写过会回 409。 */
  writeContent: (
    projectId: string,
    body: {
      entry: string
      choice: string
      payload: Record<string, Record<string, string>>
      baseRevision: number | null
    },
  ) => http.putJson<WorkspaceContentSnapshot>(`/projects/${encodeURIComponent(projectId)}/workspace-content`, body),
}
