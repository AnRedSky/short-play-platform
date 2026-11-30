import { expect, test, type Page } from '@playwright/test'

/**
 * 工作台七个阶段读真实后端：种子项目的 16 集、剧本、分镜与 8 条镜头都由
 * `scripts/seed_db.py --demo` 写进业务表，页面不得再出现任何演示兜底。
 */
const PROJECT = 'SP-10001'

async function signIn(page: Page) {
  await page.goto('/login')
  await page.getByPlaceholder('admin@example.com').fill('owner@example.com')
  await page.getByPlaceholder('请输入登录口令').fill('Owner#2026')
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/home/)
  // 流水线用例会新建立项，先把顶栏切回种子项目，保证两次看到的是同一份数据。
  const select = page.locator('.tb-project select')
  await expect(select).not.toHaveValue('')
  await select.selectOption(PROJECT)
  await expect(select).toHaveValue(PROJECT)
}

test.beforeEach(async ({ page }) => {
  await signIn(page)
})

test('工作台七个阶段可切换，分镜页读到 8 条种子镜头', async ({ page }) => {
  await page.goto(`/workspace/create?project=${PROJECT}&ep=1&stage=script&step=task`)

  const tabs = page.locator('.stage-tab')
  await expect(tabs).toHaveCount(7)

  await tabs.filter({ hasText: '分镜设计' }).click()
  await expect(page.locator('.stage-tab.is-active')).toContainText('分镜设计')
  await expect(page.locator('.canvas-title')).toContainText('分镜设计')
  await expect(page.locator('.shot-card')).toHaveCount(8)

  await tabs.filter({ hasText: '剪辑与合成' }).click()
  await expect(page.locator('.stage-tab.is-active')).toContainText('剪辑与合成')
  await expect(page.locator('.canvas-title')).toContainText('剪辑与合成')

  await tabs.filter({ hasText: '预览与导出' }).click()
  await expect(page.locator('.stage-tab.is-active')).toContainText('预览与导出')
})

test('项目接口回执与种子口径一致：16 集、生产中', async ({ page }) => {
  const token = (await page.evaluate(() => localStorage.getItem('sp_studio_access'))) ?? ''
  const response = await page.request.get('/api/v1/projects?limit=100', {
    headers: { Authorization: `Bearer ${token}` },
  })
  expect(response.status(), await response.text()).toBe(200)
  const rows = (await response.json()).data as Array<{ id: string; status: string; episodes: number }>
  const seeded = rows.find((row) => row.id === PROJECT)
  expect(seeded, JSON.stringify(rows.map((row) => row.id))).toBeTruthy()
  expect(seeded?.episodes).toBe(16)
  expect(seeded?.status).toBe('生产中')
})
