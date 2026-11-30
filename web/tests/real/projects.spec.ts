import { expect, test, type Page } from '@playwright/test'

/**
 * 真实后端数据闭环：种子项目出现在项目选择器与工作台，页面取数不再出现后端 5xx。
 */
const EMAIL = 'admin@example.com'
const PASSWORD = 'Admin#2026'
const PROJECT = 'SP-10001'
const TITLE = '示例短剧 · 十六集'

async function login(page: Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(EMAIL)
  await page.getByLabel('口令').fill(PASSWORD)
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

test('种子项目出现在顶栏项目下拉与首页', async ({ page }) => {
  await login(page)
  const select = page.locator('.tb-project select')
  // 流水线用例会新建立项，顶栏默认选最新一个；这里只要求种子项目在列表里可选。
  await expect(select).not.toHaveValue('')
  await expect(page.locator(`.tb-project option[value="${PROJECT}"]`)).toContainText(TITLE)
})

test('工作台项目页加载真实项目，接口无 5xx', async ({ page }) => {
  const failures = watchServerErrors(page)
  await login(page)
  await page.goto('/workspace/home')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await expect(page.locator('body')).toContainText(TITLE)
  expect(failures).toEqual([])
})

test('设置页读取真实配置，不再出现数据模式说明', async ({ page }) => {
  const failures = watchServerErrors(page)
  await login(page)
  await page.goto('/settings')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await expect(page.locator('body')).not.toContainText('重置数据')
  expect(failures).toEqual([])
})

test('镜头契约页加载真实项目无 5xx', async ({ page }) => {
  const failures = watchServerErrors(page)
  await login(page)
  await page.goto(`/director/shots?project=${PROJECT}`)
  await expect(page.locator('.app-topbar')).toBeVisible()
  expect(failures).toEqual([])
})
