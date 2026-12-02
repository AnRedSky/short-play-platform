import { http } from '../../api/client'
import { apiDownload } from '../../api'
import type { Row } from '../types.ts'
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
  /** 视频阶段聚合读取：分镜版本、逐镜候选、最近任务与失败原因一次取回。 */
  stage: (project: string, episode: number) =>
    http.get<Row>(`/projects/${projectRef(project)}/episodes/${episode}/video-stage`),
  /** 按镜头提交生成：镜头编号直接给后端，不再塞进提示词里。 */
  submitForShot: async (
    project: string,
    payload: { shotId: string; prompt: string; episode?: number },
  ) => {
    const task = await http.post<GenerationTaskDto>(
      `/projects/${projectRef(project)}/generation/tasks`,
      {
        capability: 'video_generation',
        prompt: payload.prompt || '按分镜提示词生成镜头画面',
        parameters: { episode_number: payload.episode ?? 0 },
        model_code: '',
        provider_code: '',
        shot_id: payload.shotId,
        max_attempts: 3,
      },
      { 'Idempotency-Key': idempotencyKey() },
    )
    return toTaskRow(task, project)
  },
  /**
   * 按集批量提交：不给镜头即整集，给了就只提交指定镜头。
   * 返回逐镜结论（新提交、已在途、重提、未通过、超并发），失败项可单独再提。
   */
  submitEpisodeBatch: (
    project: string,
    episode: number,
    options: { shotIds?: string[]; retryFailed?: boolean; maxConcurrency?: number } = {},
  ) =>
    http.post<Row>(`/projects/${projectRef(project)}/episodes/${episode}/generation-batch`, {
      capability: 'video_generation',
      prompt: '',
      parameters: { episode_number: episode },
      model_code: '',
      provider_code: '',
      max_attempts: 3,
      max_concurrency: options.maxConcurrency ?? 4,
      shot_ids: options.shotIds ?? null,
      retry_failed: options.retryFailed ?? false,
    }),
  /** 暂停：排队中与执行中的任务都可暂停，暂停后不再被调度。 */
  pause: (taskId: string) => http.post(`/generation/tasks/${resolveTaskId(taskId)}/pause`),
  /** 选中候选：只有成功且产物已落盘的任务可选，后端会拒绝空头产物。 */
  selectCandidate: (shotId: string, taskId: string) =>
    http.post(`/shots/${shotId}/candidates/${resolveTaskId(taskId)}/select`, {}),
  /** 小样试跑：少镜、短时长、低分辨率，任务带小样标记与正式任务分开计数。 */
  submitPilot: (
    project: string,
    episode: number,
    options: { shotLimit?: number; shotIds?: string[] } = {},
  ) =>
    http.post<Row>(`/projects/${projectRef(project)}/episodes/${episode}/generation-pilot`, {
      capability: 'video_generation',
      prompt: '',
      parameters: { episode_number: episode },
      model_code: '',
      provider_code: '',
      max_attempts: 3,
      shot_limit: options.shotLimit ?? 3,
      shot_ids: options.shotIds ?? null,
    }),
  /** 小样结论：逐镜最新试跑状态与能否转正式。 */
  pilotReport: (project: string, episode: number) =>
    http.get<Row>(`/projects/${projectRef(project)}/episodes/${episode}/generation-pilot`),
  /** 批次包导出：清单、逐镜表与说明三件打成 zip。 */
  batchPackage: (project: string, episode: number, includePilot = false) =>
    apiDownload(
      `/projects/${projectRef(project)}/episodes/${episode}/generation-batch/package`
        + `?format=zip&include_pilot=${includePilot ? 'true' : 'false'}`,
    ),
}
