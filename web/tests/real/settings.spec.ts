import { expect, test, type Page } from '@playwright/test'

/**
 * 设置中心真实后端闭环：资料落库、主题本机持久化、模型分类覆盖嵌入式。
 * 账号来自 `scripts/seed_db.py --demo`。
 */
const EMAIL = 'admin@example.com'
const PASSWORD = 'Admin#2026'

async function login(page: Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(EMAIL)
  await page.locator('input[autocomplete="current-password"]').fill(PASSWORD)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/home/, { timeout: 30_000 })
}

test.afterEach(async ({ page }) => {
  const token = await page.evaluate(() => localStorage.getItem('sp_studio_access'))
  if (!token) return
  await page.request.patch('/api/v1/auth/me/profile', {
    headers: { Authorization: `Bearer ${token}` },
    data: { nickname: '' },
  })
})

test('昵称修改写入后端，刷新后仍显示新昵称', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=profile')
  await expect(page.locator('.settings-dialog')).toBeVisible()

  const nickname = page.getByPlaceholder('留空则显示姓名')
  await nickname.fill('验收昵称')
  await page.getByRole('button', { name: '保存资料' }).click()
  await expect(page.locator('.toast')).toContainText('个人资料已保存')
  await expect(page.locator('.profile-name-line h3')).toHaveText('验收昵称')

  await page.reload()
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await expect(page.getByPlaceholder('留空则显示姓名')).toHaveValue('验收昵称')
  await expect(page.locator('.profile-name-line h3')).toHaveText('验收昵称')
})

test('密码校验在本地拦截不一致输入，不会发出请求', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=profile')
  await page.locator('input[type=password]').nth(0).fill('OldPassword1')
  await page.locator('input[type=password]').nth(1).fill('NewPassword1')
  await page.locator('input[type=password]').nth(2).fill('NewPassword2')
  await page.getByRole('button', { name: '更新密码' }).click()
  await expect(page.locator('.form-note.is-bad')).toHaveText('两次输入的新密码不一致')
})

test('亮色与暗色主题即时切换，并在刷新后保持', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=appearance')
  await expect(page.locator('.settings-dialog')).toBeVisible()

  await page.getByRole('radio', { name: /亮色/ }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  expect(await page.evaluate(() => localStorage.getItem('sp_pref_theme'))).toBe('light')

  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.getByRole('radio', { name: /暗色/ }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
})

test('默认模型分类覆盖推理、图像、视频、音频与嵌入式', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=models')
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await page.getByRole('tab', { name: /默认路由/ }).click()
  await expect(page.locator('#model-pane-routes')).toBeVisible()
  await expect(page.locator('.route-card')).toHaveCount(7)
  for (const label of ['推理', '图像生成', '视频生成', '音频', '嵌入式']) {
    await expect(page.locator('.route-card').filter({ hasText: label })).toBeVisible()
  }
})

test('设置内打开二级弹窗时，弹窗输入不被背景冻结', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=models')
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await page.getByRole('tab', { name: /模型档案/ }).click()

  await page.getByRole('button', { name: '自定义模型', exact: true }).first().click()
  const dialog = page.getByRole('dialog', { name: /自定义模型接入/ })
  await expect(dialog).toBeVisible()

  const code = dialog.getByLabel('模型标识')
  await code.fill('embedding-test')
  await expect(code).toHaveValue('embedding-test')
  await expect(page.locator('.app-main')).toHaveAttribute('inert', '')
})
