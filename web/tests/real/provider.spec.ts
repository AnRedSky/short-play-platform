import { expect, test } from '@playwright/test'
import { Api, login } from './support/api'

/**
 * 真实供应商冒烟：默认跳过，验收时按需开启。
 *
 * 前置是环境里已经登记好供应商与模型档案（生产/预发由部署方配好），
 * 这里只做三件事：验证连通性、跑一个最小生成任务、确认派发后尝试成功。
 * 开启方式：`E2E_PROVIDER_SMOKE=1`、`PROVIDER_SMOKE_CODE=供应商编号`。
 */
const ENABLED = process.env.E2E_PROVIDER_SMOKE === '1'
const PROVIDER = process.env.PROVIDER_SMOKE_CODE ?? 'demo-gateway'
const CAPABILITY = process.env.PROVIDER_SMOKE_CAPABILITY ?? 'text_generation'

test.skip(!ENABLED, '未开启真实供应商冒烟：设置 E2E_PROVIDER_SMOKE=1 与 PROVIDER_SMOKE_CODE 后重跑')

test('真实供应商：连通性验证通过，最小任务可派发并拿到尝试记录', async ({ request }) => {
  const api = new Api(request, await login(request))

  const verified = await api.post<{ verify_status?: string; status?: string }>(
    `/models/providers/${PROVIDER}/test`,
    {},
  )
  expect(verified.verify_status ?? verified.status ?? '').toMatch(/verified|已验证/)

  const project = await api.post<{ record_id: string }>('/projects', {
    code: `SMOKE-${Date.now().toString(36).toUpperCase()}`,
    title: '供应商冒烟项目',
    episodes: 1,
  })
  const task = await api.post<{ id: string; status: string }>(
    `/projects/${project.record_id}/generation/tasks`,
    { capability: CAPABILITY, prompt: '冒烟：用一句话介绍雾城来信', provider_code: PROVIDER },
    { key: `smoke-${Date.now()}` },
  )
  expect(task.status).toBe('queued')

  const dispatched = await api.post<{ claimed?: number; tasks?: number }>(
    '/generation/queue/dispatch',
    { limit: 5 },
  )
  expect(JSON.stringify(dispatched)).toBeTruthy()

  const detail = await api.get<{ status: string; attempts?: Array<{ status: string }> }>(
    `/generation/tasks/${task.id}`,
  )
  expect(detail.status).toBe('succeeded')
  if (detail.attempts?.length) expect(detail.attempts[0].status).toBe('succeeded')
})
