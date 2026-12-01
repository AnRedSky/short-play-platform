import { expect, test, type Page } from '@playwright/test'
import { Api, login } from './support/api'

/**
 * 获取模型：上游清单先预览，勾选写回后档案页立刻能看到。
 *
 * 默认跳过，验收时开启：`E2E_PROVIDER_SMOKE=1`，网关地址与密钥用
 * `E2E_GATEWAY_BASE_URL`、`E2E_GATEWAY_API_KEY` 指定（默认本机网关）。
 * 后端需允许访问私有网段：`PROVIDER_ALLOW_PRIVATE_NETWORKS=true`。
 */
const ENABLED = process.env.E2E_PROVIDER_SMOKE === '1'
const BASE_URL = process.env.E2E_GATEWAY_BASE_URL ?? 'http://127.0.0.1:11435/v1'
const API_KEY = process.env.E2E_GATEWAY_API_KEY ?? 'local-dev'
const MODEL = process.env.E2E_IMAGE_MODEL ?? 'sd-1.5-ggml'
/** 供应商、档案与路由都属于模型配置，只有企业管理员有权限。 */
const ADMIN = { email: 'admin@example.com', password: 'Admin#2026' }

test.skip(!ENABLED, '未开启真实供应商冒烟：设置 E2E_PROVIDER_SMOKE=1 与网关地址后重跑')

async function loginAsAdmin(page: Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(ADMIN.email)
  await page.getByLabel('口令').fill(ADMIN.password)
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

test('获取模型：上游清单先预览，写回后档案页出现该模型', async ({ page, request }) => {
  const api = new Api(request, await login(request, ADMIN))
  const code = `e2e-sync-${Date.now().toString(36)}`
  await api.post('/providers', {
    code,
    name: '界面验收清单网关',
    adapter: 'openai_compatible',
    base_url: BASE_URL,
    auth_type: 'bearer',
    api_key: API_KEY,
    capabilities: ['图像生成'],
    region: '本地',
    timeout_seconds: 240,
  })
  const probe = await api.post<{ healthy?: boolean }>(`/providers/${code}/test`, {})
  expect(probe.healthy, JSON.stringify(probe)).toBe(true)

  // 接入前：上游有模型，但一个都还没登记。
  const preview = await api.get<{ known: string[]; new: string[] }>(
    `/providers/${code}/model-preview`,
  )
  expect(preview.known).toEqual([])
  expect(preview.new).toContain(MODEL)

  const failures = watchServerErrors(page)
  await loginAsAdmin(page)
  await page.goto('/models/providers')

  const row = page.locator('tr', { hasText: code })
  await expect(row).toBeVisible({ timeout: 30_000 })
  await row.getByRole('button', { name: '获取模型' }).click()

  // 弹窗默认把上游新增项填好，保存前不会写库。
  const textarea = page.getByLabel('要登记的模型')
  await expect(textarea).toBeVisible({ timeout: 30_000 })
  await expect(textarea).toHaveValue(new RegExp(MODEL))
  await page.getByRole('button', { name: '保存选中模型' }).click()
  await expect(page.locator('.toast').filter({ hasText: '已登记' })).toBeVisible({ timeout: 30_000 })

  // 写回后档案页能看到，供应商行也显示模型数。
  await expect
    .poll(
      async () => {
        const profiles = await api.get<Array<{ model: string; provider: string }>>('/model-profiles')
        return profiles.filter((item) => item.model === MODEL && item.provider === code).length
      },
      { timeout: 30_000, intervals: [1_000, 2_000] },
    )
    .toBe(1)

  await page.goto('/models/config')
  await expect(page.locator('tr', { hasText: MODEL }).first()).toBeVisible({ timeout: 30_000 })
  await page.goto('/models/providers')
  await expect(page.locator('tr', { hasText: code })).toContainText('已验证')
  expect(failures).toEqual([])
})
