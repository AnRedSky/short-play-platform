import { expect, test, type Page } from '@playwright/test'
import { Api, login } from './support/api'
import { projectInProduction } from './support/post-stage'

/**
 * 镜头候选：真实网关产出的候选必须能在导演页被选中。
 *
 * 默认跳过，验收时开启：`E2E_PROVIDER_SMOKE=1`，网关地址与密钥用
 * `E2E_GATEWAY_BASE_URL`、`E2E_GATEWAY_API_KEY` 指定（默认本机图像网关）。
 * 后端需允许访问私有网段：`PROVIDER_ALLOW_PRIVATE_NETWORKS=true`。
 */
const ENABLED = process.env.E2E_PROVIDER_SMOKE === '1'
const BASE_URL = process.env.E2E_GATEWAY_BASE_URL ?? 'http://127.0.0.1:11435/v1'
const API_KEY = process.env.E2E_GATEWAY_API_KEY ?? 'local-dev'
const IMAGE_MODEL = process.env.E2E_IMAGE_MODEL ?? 'sd-1.5-ggml'
const OWNER = { email: 'owner@example.com', password: 'Owner#2026' }
/** 供应商与能力路由属于模型配置，只有企业管理员有权限。 */
const ADMIN = { email: 'admin@example.com', password: 'Admin#2026' }
/** 队列派发属于平台配置，由平台运维执行；正式部署由常驻 worker 承担。 */
const OPS = { email: 'ops@example.com', password: 'Ops#2026' }

test.skip(!ENABLED, '未开启真实供应商冒烟：设置 E2E_PROVIDER_SMOKE=1 与网关地址后重跑')

async function loginByPage(page: Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(OWNER.email)
  await page.getByLabel('口令').fill(OWNER.password)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/home/, { timeout: 30_000 })
}

function watchServerErrors(page: Page) {
  const failures: string[] = []
  page.on('response', (response) => {
    if (response.url().includes('/api/v1') && response.status() >= 500) {
      failures.push(`${response.status()} ${response.request().method()} ${response.url()}`)
    }
  })
  return failures
}

/** 登记供应商、验证连通性、登记档案并配置图像能力路由，让派发有真实出口。 */
async function wireImageGateway(api: Api): Promise<void> {
  const providerCode = `e2e-img-${Date.now().toString(36)}`
  await api.post('/providers', {
    code: providerCode,
    name: '界面验收图像网关',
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
    note: '界面验收：候选产物选用',
  })
  await api.post('/capabilities/image_generation/route', {
    primary_id: profile.id,
    fallback: '无',
    reason: '界面验收：候选产物选用',
  })
}

test('镜头候选：真实产物可入库，界面选用后标记已选中', async ({ page, request }) => {
  // 供应商登记与能力路由归模型配置权限，用企业管理员；项目与派发用项目负责人。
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
    { key: `cand-${Date.now()}` },
  )
  // 队列派发是平台级动作（platform.config），由平台运维账号触发；任务本身归项目。
  const opsApi = new Api(request, await login(request, OPS))
  await opsApi.post('/generation/queue/dispatch', { limit: 5 })

  await expect
    .poll(
      async () => (await api.get<{ status: string }>(`/generation/tasks/${task.id}`)).status,
      { timeout: 180_000, intervals: [2_000, 5_000, 10_000] },
    )
    .toBe('succeeded')

  const candidates = await api.get<Array<{ task_id: string; selectable: boolean; selected: boolean }>>(
    `/shots/${stage.shotId}/candidates`,
  )
  expect(candidates.length).toBeGreaterThan(0)
  expect(candidates[0].selectable).toBe(true)
  expect(candidates[0].selected).toBe(false)

  const failures = watchServerErrors(page)
  await loginByPage(page)

  const select = page.locator('.tb-project select')
  await expect(select.locator(`option[value="${stage.code}"]`)).toHaveCount(1)

  await page.goto('/director/shots')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await select.selectOption(stage.code)

  // 镜头是卡片式清单，按镜号打开详情。
  const shotCard = page.getByRole('button', { name: /查看镜头 SH-01/ })
  await expect(shotCard).toBeVisible()
  await shotCard.click()

  const drawer = page.locator('.drawer').first()
  await expect(drawer).toBeVisible()
  await drawer.getByRole('button', { name: /候选产物/ }).click()
  await drawer.getByRole('button', { name: '选用此版本' }).click()
  await expect(page.locator('.toast').filter({ hasText: '已选用' })).toBeVisible()
  await expect(drawer.getByText('（已选中）')).toBeVisible()
  await expect(drawer.getByRole('button', { name: '选用此版本' })).toHaveCount(0)
  expect(failures).toEqual([])
})
