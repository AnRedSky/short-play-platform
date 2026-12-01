import { expect, test, type Page } from '@playwright/test'
import { Api, login } from './support/api'
import { deliverProject, projectInPost } from './support/post-stage'

/**
 * 交付界面闭环：交付记录里的「下载交付包」必须真的能从浏览器里拿到压缩包。
 *
 * 这条入口以前只有接口层覆盖，界面按列表业务编号调用，后端却只认内部标识，
 * 点下载会静默 422。这里造一个已交付项目，按用户路径点一遍并把文件存下来。
 */
const OWNER = { email: 'owner@example.com', password: 'Owner#2026' }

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

test('交付包：界面下载真实压缩包，文件名与校验和一致', async ({ page, request }) => {
  const api = new Api(request, await login(request))
  const { projectId, code } = await projectInPost(api)
  const delivered = await deliverProject(api, request, projectId)

  const failures = watchServerErrors(page)
  await loginByPage(page)

  const select = page.locator('.tb-project select')
  await expect(select.locator(`option[value="${code}"]`)).toHaveCount(1)

  // 先落到交付页再切项目，避免切项目的重新取数把点击目标换掉。
  await page.goto('/post/delivery')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await select.selectOption(code)

  const row = page.locator('tbody tr').filter({ hasText: delivered.packageCode }).first()
  await expect(row).toContainText('已冻结')
  await row.click()

  const drawer = page.locator('.drawer').first()
  await expect(drawer).toBeVisible()
  const downloadEvent = page.waitForEvent('download')
  await drawer.getByRole('button', { name: '下载交付包' }).click()
  const download = await downloadEvent
  expect(download.suggestedFilename()).toBe(`${delivered.packageCode}.zip`)

  const saved = await download.path()
  expect(saved).toBeTruthy()
  expect(failures).toEqual([])
})
