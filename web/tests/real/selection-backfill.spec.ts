import { expect, test } from '@playwright/test'
import { Api, login } from './support/api'
import { projectInProduction } from './support/post-stage'

/**
 * 候选选中回填：真实网关出图后，选中该候选就该在该集时间线上出现片段，
 * 不需要再人工传一遍成片。
 *
 * 默认跳过，验收时开启：`E2E_PROVIDER_SMOKE=1`，网关地址与密钥用
 * `E2E_GATEWAY_BASE_URL`、`E2E_GATEWAY_API_KEY` 指定（默认本机图像网关）。
 * 后端需允许访问私有网段：`PROVIDER_ALLOW_PRIVATE_NETWORKS=true`。
 */
const ENABLED = process.env.E2E_PROVIDER_SMOKE === '1'
const BASE_URL = process.env.E2E_GATEWAY_BASE_URL ?? 'http://127.0.0.1:11435/v1'
const API_KEY = process.env.E2E_GATEWAY_API_KEY ?? 'local-dev'
const IMAGE_MODEL = process.env.E2E_IMAGE_MODEL ?? 'sd-1.5-ggml'
const ADMIN = { email: 'admin@example.com', password: 'Admin#2026' }
const OPS = { email: 'ops@example.com', password: 'Ops#2026' }

test.skip(!ENABLED, '未开启真实供应商冒烟：设置 E2E_PROVIDER_SMOKE=1 与网关地址后重跑')

type Clip = { shot: number; label: string; asset: string; start: number; end: number }
type Backfill = {
  applied: boolean
  created?: boolean
  reason?: string
  timeline?: string
  version?: number
  asset?: string
}

async function wireImageGateway(api: Api): Promise<void> {
  const providerCode = `e2e-fill-${Date.now().toString(36)}`
  await api.post('/providers', {
    code: providerCode,
    name: '回填验收图像网关',
    adapter: 'openai_compatible',
    base_url: BASE_URL,
    auth_type: 'bearer',
    api_key: API_KEY,
    capabilities: ['image_generation'],
    region: '本地',
    timeout_seconds: 240,
  })
  const probe = await api.post<{ healthy?: boolean }>(`/providers/${providerCode}/test`, {})
  expect(probe.healthy, JSON.stringify(probe)).toBe(true)

  const profile = await api.post<{ id: string }>('/model-profiles', {
    provider: providerCode,
    model: IMAGE_MODEL,
    cap: 'image_generation',
    io_spec: '文本 → 512×512 PNG',
    limits: '单次 1 张，≤512×512',
    price_note: '本地算力自付',
    license: '本地部署，模型许可遵循上游',
    status: '启用',
    note: '回填验收：候选选中',
  })
  await api.post('/capabilities/image_generation/route', {
    primary_id: profile.id,
    fallback: '无',
    reason: '回填验收：候选选中',
  })
}

test('候选选中：真实产物入库后自动回填该集时间线', async ({ request }) => {
  const adminApi = new Api(request, await login(request, ADMIN))
  await wireImageGateway(adminApi)

  const api = new Api(request, await login(request))
  const stage = await projectInProduction(api)
  const task = await api.post<{ id: string; status: string }>(
    `/projects/${stage.projectId}/generation/tasks`,
    {
      capability: 'image_generation',
      prompt: '雨夜邮局外景，霓虹在积水里散开，35 毫米胶片质感',
      shot_id: stage.shotId,
      parameters: { width: 512, height: 512 },
    },
    { key: `fill-${Date.now()}` },
  )
  const opsApi = new Api(request, await login(request, OPS))
  await opsApi.post('/generation/queue/dispatch', { limit: 5 })

  await expect
    .poll(
      async () => (await api.get<{ status: string }>(`/generation/tasks/${task.id}`)).status,
      { timeout: 180_000, intervals: [2_000, 5_000, 10_000] },
    )
    .toBe('succeeded')

  // 时间线只在后期阶段允许建，先把项目推到「后期制作中」再选中。
  await api.transition(stage.projectId, 'toPost')

  const selected = await api.post<{ timeline?: Backfill }>(
    `/shots/${stage.shotId}/candidates/${task.id}/select`,
    {},
  )
  const backfill = selected.timeline
  expect(backfill?.applied, JSON.stringify(backfill)).toBe(true)
  expect(backfill?.created).toBe(true)
  expect(String(backfill?.timeline ?? '')).not.toBe('')

  const timeline = await api.get<{
    versionNumber: number
    duration: string
    trackItems: Array<{ kind: string; items: Clip[] }>
  }>(`/timelines/${String(backfill?.timeline)}`)
  const video = timeline.trackItems.find((track) => track.kind === 'video')
  expect(video, JSON.stringify(timeline.trackItems)).toBeTruthy()
  expect(video?.items).toHaveLength(1)
  expect(video?.items[0].shot).toBe(1)
  expect(video?.items[0].label).toContain('SH-01')
  expect(String(video?.items[0].asset ?? '')).not.toBe('')

  // 再选一次同一条候选：复用素材，只更新同一片段，不重复追加。
  const again = await api.post<{ timeline?: Backfill }>(
    `/shots/${stage.shotId}/candidates/${task.id}/select`,
    {},
  )
  expect(again.timeline?.applied).toBe(true)
  expect(again.timeline?.created).toBe(false)
  const replay = await api.get<{ trackItems: Array<{ kind: string; items: Clip[] }> }>(
    `/timelines/${String(backfill?.timeline)}`,
  )
  expect(replay.trackItems.find((track) => track.kind === 'video')?.items).toHaveLength(1)
})
