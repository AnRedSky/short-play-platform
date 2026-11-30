import { expect, type APIRequestContext } from '@playwright/test'

/**
 * 真实后端端到的接口夹具：登录拿令牌，之后所有安排数据都走真实接口。
 * 断言只看接口回执（状态码 + 业务字段），不读任何本地演示数据。
 */
export const API = '/api/v1'
/** 流水线要立项、审核、后期、终审与交付，用项目负责人身份跑全链路。 */
export const ADMIN = { email: 'owner@example.com', password: 'Owner#2026' }

export interface Envelope<T = Record<string, unknown>> {
  data: T
  meta?: Record<string, unknown>
}

export async function login(
  request: APIRequestContext,
  credentials: { email: string; password: string } = ADMIN,
): Promise<string> {
  const response = await request.post(`${API}/auth/login`, { data: credentials })
  expect(response.status(), await response.text()).toBe(200)
  const body = (await response.json()) as Envelope<{ access_token: string }>
  return body.data.access_token
}

export class Api {
  constructor(
    private readonly request: APIRequestContext,
    private readonly token: string,
  ) {}

  private headers(idempotencyKey?: string): Record<string, string> {
    const headers: Record<string, string> = { Authorization: `Bearer ${this.token}` }
    if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey
    return headers
  }

  async post<T = Record<string, unknown>>(
    path: string,
    data: Record<string, unknown> = {},
    options: { key?: string } = {},
  ): Promise<T> {
    const response = await this.request.post(`${API}${path}`, {
      data,
      headers: this.headers(options.key),
    })
    expect(response.status(), `${path} → ${await response.text()}`).toBeLessThan(300)
    return (await response.json()).data as T
  }

  async patch<T = Record<string, unknown>>(
    path: string,
    data: Record<string, unknown> = {},
  ): Promise<T> {
    const response = await this.request.patch(`${API}${path}`, {
      data,
      headers: this.headers(),
    })
    expect(response.status(), `${path} → ${await response.text()}`).toBeLessThan(300)
    return (await response.json()).data as T
  }

  async get<T = Record<string, unknown>>(path: string): Promise<T> {
    const response = await this.request.get(`${API}${path}`, { headers: this.headers() })
    expect(response.status(), `${path} → ${await response.text()}`).toBeLessThan(300)
    return (await response.json()).data as T
  }

  /** 故意失败的调用：返回状态码与错误体，交给用例断言回执口径。 */
  async fails(
    path: string,
    data: Record<string, unknown> = {},
    options: { key?: string } = {},
  ): Promise<{ status: number; code: string; message: string; details: unknown }> {
    const response = await this.request.post(`${API}${path}`, {
      data,
      headers: this.headers(options.key),
    })
    const body = await response.json().catch(() => ({ error: {} }))
    const error = (body as { error?: { code?: string; message?: string; details?: unknown } }).error
    return {
      status: response.status(),
      code: error?.code ?? '',
      message: error?.message ?? '',
      details: error?.details,
    }
  }

  async transition(
    projectId: string,
    action: string,
    options: { reason?: string; key?: string } = {},
  ): Promise<Record<string, unknown>> {
    return this.post(
      `/projects/${projectId}/transitions`,
      { action, reason: options.reason ?? '' },
      { key: options.key },
    )
  }

  async projectStatus(projectId: string): Promise<string> {
    const project = await this.get<{ status: string }>(`/projects/${projectId}`)
    return project.status
  }
}

export interface PipelineIds {
  projectId: string
  code: string
}

/** 建一个单集项目：立项、启动、确认方案，落到「剧本创作中」。 */
export async function createProject(api: Api, code: string): Promise<PipelineIds> {
  const project = await api.post<{ record_id: string; id: string }>('/projects', {
    code,
    title: `端到端验收 · ${code}`,
    summary: '真实后端端到端用例自建项目，不依赖任何预置演示数据。',
    episodes: 1,
    budget: 3000,
    genre: '都市悬疑',
  })
  await api.transition(project.record_id, 'start')
  await api.transition(project.record_id, 'confirmBrief')
  return { projectId: project.record_id, code: project.id }
}
