import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { projectRef } from '../projects/registry'
import { videoApi } from '../video'

/** 导演域：镜头契约与生成任务发起 */
export const directorApi = {
  /** 镜头清单按项目收口：两个数据源共用项目级聚合路径。 */
  shots: (project: string, limit = 60) =>
    http.list<Row>(`/projects/${projectRef(project)}/shots`, { limit }),
  /** 生成任务统一走视频域：项目级路径、能力族映射与幂等键只保留一处。 */
  createTask: (payload: Record<string, unknown>) => videoApi.createTask(payload),
}
