import type { Row } from '../types.ts'
import { TASK_STATUS_LABELS, fallbackNote } from '../../composables/taskRow'

export interface GenerationTaskDto {
  id: string
  project_id: string
  capability: string
  provider_code: string
  model_code: string
  status: string
  attempt_count: number
  max_attempts: number
  error_message?: string | null
  request_payload: Record<string, unknown>
  result_payload: Record<string, unknown>
  created_at?: string | null
}

export interface TaskAttemptDto {
  attempt_number: number
  status: string
  error_code?: string | null
  started_at?: string | null
  finished_at?: string | null
  /** 后端按错误码与开始时间回填展示字段；缺失时页面兜底。 */
  id?: string
  at?: string
}

/**
 * 任务状态中文口径与任务规格页共用一份（composables/taskRow.ts）。
 *
 * 此前这里自留一张表，把「已暂停」并进排队中、「取消申请中」并进执行中、
 * 「已取消」并进失败，同一个任务在规格页与创作台看到两种说法。
 */
const PAGE_STATUS = TASK_STATUS_LABELS

const CAPABILITY_LABEL: Record<string, string> = {
  text_generation: '文本生成',
  image_generation: '图片生成',
  video_generation: '视频生成',
  tts: '音频合成',
  asr: '语音识别',
  music_generation: '音乐生成',
  lip_sync: '口型校验',
}

const KIND_CAPABILITY: Record<string, string> = {
  '视频生成': 'video_generation',
  '音频合成': 'tts',
  '语音合成': 'tts',
  // 口型同步是独立能力（视频 + 音频 → 视频，按秒计费），不能落到视频生成。
  '口型校验': 'lip_sync',
  '参考资产校验': 'image_generation',
  '视觉理解': 'image_generation',
  '推理': 'text_generation',
  '媒体转码': 'video_generation',
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i
const taskIds = new Map<string, string>()

function paramsOf(task: GenerationTaskDto): Record<string, unknown> {
  const payload = task.request_payload ?? {}
  const params = payload.parameters
  return params && typeof params === 'object' ? (params as Record<string, unknown>) : {}
}

function numberOr(value: unknown, fallback = 0): number {
  const number = Number(value)
  return Number.isFinite(number) ? number : fallback
}

function clock(iso?: string | null): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
}

export function toTaskRow(task: GenerationTaskDto, projectCode: string): Row {
  const params = paramsOf(task)
  const rawId = String(task.id ?? '')
  // 真实后端只给 UUID，按前八位生成稳定展示号。
  const displayId = String(params.display_id ?? `T-${rawId.replace(/-/g, '').slice(0, 8).toUpperCase()}`)
  taskIds.set(displayId, rawId)
  const kind = String(params.kind_label ?? CAPABILITY_LABEL[task.capability] ?? task.capability)
  const result = task.result_payload ?? {}
  return {
    id: displayId,
    taskId: task.id,
    project: projectCode,
    ep: numberOr(params.episode_number, 0),
    scene: String(params.scene_label ?? '—'),
    shot: String(params.shot_label ?? '—'),
    kind,
    stage: String(params.stage ?? '视频生产'),
    status: PAGE_STATUS[task.status] ?? task.status,
    priority: String(params.priority ?? '中'),
    deps: [],
    parallelGroup: String(params.parallel_group ?? ''),
    input: String(params.input ?? `${projectCode} · ${kind}`),
    output: String(params.output ?? result.kind ?? '—'),
    model: task.model_code,
    config: task.provider_code,
    executor: String(params.executor ?? '—'),
    resourceOwner: String(params.resource_owner ?? '—'),
    attempt: task.attempt_count,
    maxAttempts: task.max_attempts,
    est: numberOr(params.est_seconds, 0),
    actual: numberOr(result.duration_seconds, 0),
    failedCost: 0,
    submitAt: clock(task.created_at),
    failReason: task.error_message || '—',
    // 降级留痕：主模型失败后换到哪个模型，一眼可见。
    fallbackNote: fallbackNote(task as unknown as Row),
    qc: String(params.qc ?? '待检'),
  }
}

export function toAttemptRow(attempt: TaskAttemptDto, taskId: string): Row {
  return {
    id: attempt.id ?? `AT-${taskId}-${attempt.attempt_number}`,
    n: attempt.attempt_number,
    at: attempt.at ?? clock(attempt.started_at),
    status: attempt.status === 'succeeded' ? '成功' : attempt.status === 'failed' ? '失败' : '执行中',
    fail: attempt.error_code || '—',
  }
}

export function toCreatePayload(payload: Record<string, unknown>) {
  const project = String(payload.project ?? '')
  const kind = String(payload.kind ?? '视频生成')
  const capability = KIND_CAPABILITY[kind] ?? 'video_generation'
  const episode = numberOr(payload.ep, 0)
  const shot = String(payload.shot ?? '—')
  const scene = String(payload.scene ?? '—')
  const priority = String(payload.priority ?? '中')
  const est = numberOr(payload.est, 0)
  return {
    capability,
    prompt: `${kind} · ${project} · E${episode} ${shot} · ${priority}优先级 · ${est}s`,
    parameters: {
      episode_number: episode,
      shot_label: shot,
      scene_label: scene,
      priority,
      est_seconds: est,
      kind_label: kind,
      stage: String(payload.stage ?? '视频生产'),
      input: String(payload.input ?? `${project} · E${episode} ${shot}`),
      output: String(payload.output ?? (capability === 'video_generation' ? 'MP4 1080×1920' : '—')),
    },
    // 供应商与模型留空，由后端按该能力的主模型路由决定；指名就必须是登记过的。
    model_code: '',
    provider_code: '',
    max_attempts: 3,
  }
}

export function rememberTask(displayId: string, backendId: string) {
  taskIds.set(displayId, backendId)
}

export function resolveTaskId(value: string): string {
  if (UUID_RE.test(value)) return value
  return taskIds.get(value) ?? value
}

export function idempotencyKey(): string {
  return globalThis.crypto?.randomUUID?.() ?? `task-${Date.now()}-${Math.random().toString(16).slice(2)}`
}
