import { http } from '../../api/client'
import { projectRef } from '../projects/registry'
import {
  idempotencyKey,
  resolveTaskId,
  toAttemptRow,
  toCreatePayload,
  toTaskRow,
  type GenerationTaskDto,
  type TaskAttemptDto,
} from './contract'

interface TaskDetailDto extends GenerationTaskDto {
  attempts?: TaskAttemptDto[]
}

/**
 * 视频生成域：页面用中文状态与业务码，服务层负责映射到后端 capability / UUID。
 *
 * 演示传输层与真实后端共用同一组路径：演示层按真实路径回放数据，页面不再感知数据源。
 */
export const videoApi = {
  tasks: async (project: string, limit = 100) => {
    const result = await http.list<GenerationTaskDto>(
      `/projects/${projectRef(project)}/generation/tasks`,
      { page: 1, page_size: limit },
    )
    return { ...result, rows: result.rows.map((task) => toTaskRow(task, project)) }
  },
  attempts: async (taskId: string) => {
    const detail = await http.get<TaskDetailDto>(`/generation/tasks/${resolveTaskId(taskId)}`)
    return (detail.attempts ?? []).map((attempt) => toAttemptRow(attempt, taskId))
  },
  retry: (taskId: string) => http.post(`/generation/tasks/${resolveTaskId(taskId)}/retry`),
  cancel: (taskId: string) => http.post(`/generation/tasks/${resolveTaskId(taskId)}/cancel`),
  /** 后端没有“手工改任务状态”：页面推进队列的语义落到调度一次。 */
  updateTask: () => http.post('/generation/queue/dispatch', { limit: 1 }),
  createTask: async (payload: Record<string, unknown>) => {
    const project = String(payload.project ?? '')
    const task = await http.post<GenerationTaskDto>(
      `/projects/${projectRef(project)}/generation/tasks`,
      toCreatePayload(payload),
      { 'Idempotency-Key': idempotencyKey() },
    )
    return toTaskRow(task, project)
  },
}
