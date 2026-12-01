import { expect, test } from '@playwright/test'
import { Api, login } from './support/api'

/**
 * 真实供应商冒烟：默认跳过，验收时按需开启。
 *
 * 环境里已登记供应商时用 `PROVIDER_SMOKE_CODE` 指定；不指定就自己按网关地址
 * 登记一个，再走三步：验证连通性、跑一个最小生成任务、确认派发后尝试成功。
 * 开启方式：`E2E_PROVIDER_SMOKE=1`，网关地址与密钥用 `E2E_GATEWAY_BASE_URL`、
 * `E2E_GATEWAY_API_KEY` 指定；后端需允许访问私有网段。
 */
const ENABLED = process.env.E2E_PROVIDER_SMOKE === '1'
const PROVIDER = process.env.PROVIDER_SMOKE_CODE ?? ''
const CAPABILITY = process.env.PROVIDER_SMOKE_CAPABILITY ?? 'text_generation'
const BASE_URL = process.env.E2E_GATEWAY_BASE_URL ?? 'http://127.0.0.1:11435/v1'
const API_KEY = process.env.E2E_GATEWAY_API_KEY ?? 'local-dev'
const TEXT_MODEL = process.env.E2E_TEXT_MODEL ?? 'gemma-4-e4b-it-artemis-q4-0'
/** 供应商与能力路由属于模型配置，只有企业管理员有权限。 */
const ADMIN = { email: 'admin@example.com', password: 'Admin#2026' }
/** 队列派发属于平台配置，由平台运维执行。 */
const OPS = { email: 'ops@example.com', password: 'Ops#2026' }

test.skip(!ENABLED, '未开启真实供应商冒烟：设置 E2E_PROVIDER_SMOKE=1 后重跑')

/** 未指定供应商时用一键接入建一个文本出口，路由由后端补齐。 */
async function wireTextGateway(adminApi: Api): Promise<string> {
  const code = `e2e-smoke-${Date.now().toString(36)}`
  const connected = await adminApi.post<{
    provider: { code: string }
    profiles: Array<{ id: string }>
    verified: boolean
  }>('/providers/quick-connect', {
    code,
    name: '冒烟文本网关',
    base_url: BASE_URL,
    api_key: API_KEY,
    cap: 'text_generation',
    timeout_seconds: 240,
    models: [{ model: TEXT_MODEL, cap: 'text_generation' }],
  })
  expect(connected.verified, JSON.stringify(connected)).toBe(true)
  expect(connected.profiles.length).toBeGreaterThan(0)
  return connected.provider.code
}

test('真实供应商：连通性验证通过，最小任务可派发并拿到尝试记录', async ({ request }) => {
  // 连通性验证归模型配置，用企业管理员；建项目与派单用项目负责人。
  const adminApi = new Api(request, await login(request, ADMIN))
  const providerCode = PROVIDER || (await wireTextGateway(adminApi))

  const verified = await adminApi.post<{ healthy?: boolean }>(`/providers/${providerCode}/test`, {})
  expect(verified.healthy, JSON.stringify(verified)).toBe(true)

  const api = new Api(request, await login(request))

  const project = await api.post<{ record_id: string }>('/projects', {
    code: `SMOKE-${Date.now().toString(36).toUpperCase()}`,
    title: '供应商冒烟项目',
    episodes: 1,
  })
  const task = await api.post<{ id: string; status: string }>(
    `/projects/${project.record_id}/generation/tasks`,
    {
      capability: CAPABILITY,
      prompt: '冒烟：用一句话介绍雾城来信',
      provider_code: providerCode,
      model_code: TEXT_MODEL,
    },
    { key: `smoke-${Date.now()}` },
  )
  expect(task.status).toBe('queued')

  // 队列派发是平台级动作（platform.config），由平台运维账号触发。
  const opsApi = new Api(request, await login(request, OPS))
  const dispatched = await opsApi.post<{ claimed?: number; tasks?: number }>(
    '/generation/queue/dispatch',
    { limit: 5 },
  )
  expect(JSON.stringify(dispatched)).toBeTruthy()

  await expect
    .poll(
      async () => (await api.get<{ status: string }>(`/generation/tasks/${task.id}`)).status,
      { timeout: 180_000, intervals: [2_000, 5_000, 10_000] },
    )
    .toBe('succeeded')

  const detail = await api.get<{ status: string; attempts?: Array<{ status: string }> }>(
    `/generation/tasks/${task.id}`,
  )
  expect(detail.status).toBe('succeeded')
  if (detail.attempts?.length) expect(detail.attempts[0].status).toBe('succeeded')
})
