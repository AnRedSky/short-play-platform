import { expect, test, type Page } from '@playwright/test'

/**
 * 真实后端登录闭环：未登录必跳登录页，口令换令牌，刷新保持会话，退出即失效。
 * 账号来自 `scripts/seed_db.py --demo`。
 */
const EMAIL = 'admin@example.com'
const PASSWORD = 'Admin#2026'

async function login(page: Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(EMAIL)
  await page.getByLabel('口令').fill(PASSWORD)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/home/, { timeout: 30_000 })
}

test('未登录访问业务页会落到登录页并带上回跳地址', async ({ page }) => {
  await page.goto('/workspace/home')
  await expect(page).toHaveURL(/\/login/)
  expect(page.url()).toContain('redirect=')
  expect(decodeURIComponent(page.url())).toContain('/workspace/home')
  await expect(page.getByRole('heading', { name: '登录短剧智能生产平台' })).toBeVisible()
})

test('口令错误留在登录页并给出提示', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('账号').fill(EMAIL)
  await page.getByLabel('口令').fill('wrong-password')
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page.locator('.login-error')).toContainText('账号或口令不正确')
  await expect(page).toHaveURL(/\/login/)
})

test('账号口令登录后进入首页，顶栏显示真实数据与账号名', async ({ page }) => {
  await login(page)
  await expect(page.locator('.mode-hint')).toHaveText('真实后端数据')
  await expect(page.locator('.tb-account')).toContainText('示例企业管理员')
  await expect(page.getByRole('button', { name: '退出' })).toBeVisible()
  // 令牌确实落在前端存储里，后续请求靠它带 Authorization。
  const token = await page.evaluate(() => localStorage.getItem('sp_studio_access'))
  expect(token).toBeTruthy()
})

test('刷新页面保持登录态，不再跳回登录页', async ({ page }) => {
  await login(page)
  await page.reload()
  await expect(page).toHaveURL(/\/home/)
  await expect(page.locator('.tb-account')).toContainText('示例企业管理员')
})

test('退出登录后令牌被清空，业务页重新要求登录', async ({ page }) => {
  await login(page)
  await page.getByRole('button', { name: '退出' }).click()
  await expect(page).toHaveURL(/\/login/)
  expect(await page.evaluate(() => localStorage.getItem('sp_studio_access'))).toBeNull()

  await page.goto('/home')
  await expect(page).toHaveURL(/\/login/)
})
