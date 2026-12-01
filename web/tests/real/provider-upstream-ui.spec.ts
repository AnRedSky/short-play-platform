import { expect, test } from '@playwright/test'
import { Api, login } from './support/api'

/**
 * 模型配置界面：换主模型前先给影响预览，上游巡检把待新增 / 待移除提示到行上。
 *
 * 默认跳过，验收时开启：`E2E_PROVIDER_SMOKE=1`，网关地址与密钥用
 * `E2E_GATEWAY_BASE_URL`、`E2E_GATEWAY_API_KEY` 指定；后端需允许访问私有网段。
 */
const ENABLED = process.env.E2E_PROVIDER_SMOKE === '1'
const BASE_URL = process.env.E2E_GATEWAY_BASE_URL ?? 'http://127.0.0.1:11435/v1'
const API_KEY = process.env.E2E_GATEWAY_API_KEY ?? 'local-dev'
const IMAGE_MODEL = process.env.E2E_IMAGE_MODEL ?? 'sd-1.5-ggml'
const TEXT_MODEL = process.env.E2E_TEXT_MODEL ?? 'gemma-4-e4b-it-artemis-q4-0'
const ALT_TEXT_MODEL = process.env.E2E_ALT_TEXT_MODEL ?? 'qwen3.5-9b-deepseek-v4-flash'
const ADMIN = { email: 'admin@example.com', password: 'Admin#2026' }

test.skip(!ENABLED, '未开启真实供应商冒烟：设置 E2E_PROVIDER_SMOKE=1 与网关地址后重跑')

async function loginAsAdmin(page: import('@playwright/test').Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(ADMIN.email)
  await page.getByLabel('口令').fill(ADMIN.password)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/home/, { timeout: 30_000 })
}

test('换主模型与上游巡检：影响先预览，行上直接提示待新增', async ({ page, request }) => {
  const api = new Api(request, await login(request, ADMIN))
  const code = `e2e-ops-${Date.now().toString(36)}`
  // 只登记一个模型，其余上游模型留给巡检报「待新增」。
  const connected = await api.post<{ provider: { code: string }; profiles: Array<{ id: string }> }>(
    '/providers/quick-connect',
    {
      code,
      name: '界面验收巡检网关',
      base_url: BASE_URL,
      api_key: API_KEY,
      cap: 'image_generation',
      timeout_seconds: 240,
      models: [{ model: IMAGE_MODEL, cap: 'image_generation' }],
    },
  )
  expect(connected.profiles.length).toBe(1)
  const preview = await api.get<{ new: string[] }>(`/providers/${code}/model-preview`)
  const pendingAdd = preview.new.length
  expect(pendingAdd).toBeGreaterThan(0)

  await loginAsAdmin(page)
  await page.goto('/models/providers')
  const row = page.locator('tr', { hasText: code })
  await expect(row).toBeVisible({ timeout: 30_000 })
  // 巡检前还没比对过。
  await expect(row).toContainText('未巡检')

  await page.getByRole('button', { name: '巡检上游' }).click()
  await expect(page.locator('.toast').filter({ hasText: /已检查|巡检/ })).toBeVisible({
    timeout: 30_000,
  })
  await expect(row).toContainText(`+${pendingAdd}`, { timeout: 30_000 })
  const listed = await api.get<Array<{ code: string; upstreamCheckedAt: string }>>('/providers')
  expect(listed.find((item) => item.code === code)?.upstreamCheckedAt ?? '—').not.toBe('—')

  // 换主模型：先看影响预览，再提交。
  await api.post('/providers/quick-connect', {
    name: '界面验收备用文本网关',
    base_url: BASE_URL,
    api_key: API_KEY,
    cap: 'text_generation',
    timeout_seconds: 240,
    models: [
      { model: TEXT_MODEL, cap: 'text_generation' },
      { model: ALT_TEXT_MODEL, cap: 'text_generation' },
    ],
  })

  await page.goto('/models/config')
  const altRow = page.locator('tr', { hasText: ALT_TEXT_MODEL }).first()
  await expect(altRow).toBeVisible({ timeout: 30_000 })
  await altRow.getByRole('button', { name: '设为主模型' }).click()

  const dialog = page.locator('.dialog, [role="dialog"]').first()
  await expect(dialog).toBeVisible({ timeout: 30_000 })
  await expect(dialog).toContainText('当前主模型')
  await expect(dialog).toContainText('同能力还有')
  await dialog.getByLabel('切换原因').fill('界面验收：主模型切换')
  await dialog.getByRole('button', { name: '确认切换' }).click()
  await expect(page.locator('.toast').filter({ hasText: '设为主模型' }).or(
    page.locator('.toast').filter({ hasText: '已把' }),
  )).toBeVisible({ timeout: 30_000 })

  const capabilities = await api.get<Array<{ code: string; routePrimary: string }>>('/capabilities')
  const text = capabilities.find((item) => item.code === 'text_generation')
  expect(text?.routePrimary ?? '').toContain(ALT_TEXT_MODEL)

  // 切换回执：刚切换、还没有新任务跑完时给「等待首轮」的结论。
  await altRow.getByRole('button', { name: '切换回执' }).click()
  const receipt = page.locator('.dialog, [role="dialog"]').first()
  await expect(receipt).toBeVisible({ timeout: 30_000 })
  await expect(receipt).toContainText('切换前基线')
  await expect(receipt).toContainText('切换后首轮')
  await expect(receipt).toContainText('等待首轮')

  // 收益趋势：把刚切过的两版摆在一起，缺样本时如实说样本不足。
  await receipt.getByRole('button', { name: '关闭', exact: true }).click()
  await expect(receipt).toBeHidden({ timeout: 15_000 })
  await altRow.getByRole('button', { name: '收益趋势' }).click()
  const trend = page.locator('.dialog, [role="dialog"]').first()
  await expect(trend).toBeVisible({ timeout: 30_000 })
  await expect(trend).toContainText('收益趋势')
  await expect(trend).toContainText('个版本')
  await expect(trend).toContainText('第 3 版')
  await expect(trend.locator('textarea').first()).toHaveValue(/成功率/)
  await expect(trend.locator('textarea').last()).toHaveValue(new RegExp(ALT_TEXT_MODEL))
})

test('常驻巡检：到期项按钮按间隔判断，未到期不重复打上游', async ({ page, request }) => {
  const api = new Api(request, await login(request, ADMIN))
  const code = `e2e-cron-${Date.now().toString(36)}`
  await api.post('/providers/quick-connect', {
    code,
    name: '界面验收常驻巡检网关',
    base_url: BASE_URL,
    api_key: API_KEY,
    cap: 'image_generation',
    timeout_seconds: 240,
    models: [{ model: IMAGE_MODEL, cap: 'image_generation' }],
  })
  const plan = await api.get<{ intervalMinutes: number; due: number }>('/providers/upstream-plan')
  expect(plan.intervalMinutes).toBeGreaterThan(0)
  expect(plan.due).toBeGreaterThan(0)

  await loginAsAdmin(page)
  await page.goto('/models/providers')
  const row = page.locator('tr', { hasText: code })
  await expect(row).toBeVisible({ timeout: 30_000 })
  await expect(page.getByRole('columnheader', { name: '下次巡检' })).toBeVisible()

  await page.getByRole('button', { name: '巡检到期项' }).click()
  await expect(page.locator('.toast').filter({ hasText: /到期供应商|间隔/ })).toBeVisible({
    timeout: 30_000,
  })
  await page.waitForTimeout(500)

  // 刚巡检过就都不到期：再点一次应说明没有到期项，而不是重复拉上游。
  await page.getByRole('button', { name: '巡检到期项' }).click()
  await expect(page.locator('.toast').filter({ hasText: '没有到期' })).toBeVisible({
    timeout: 30_000,
  })
})
