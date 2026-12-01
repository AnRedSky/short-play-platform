import { expect, test, type Page } from '@playwright/test'
import { Api, login } from './support/api'
import { EPISODE_TITLE, projectInPost } from './support/post-stage'

/**
 * 后期界面闭环：时间线的「新建」与「冻结」走真实浏览器与真实接口。
 *
 * 这两个动作以前只在接口层可用、界面上没有入口，出片必然被
 * `TIMELINE_NOT_FROZEN` 拦住。这里按用户实际路径点一遍，并顺带守住
 * 轨道载荷与后端轨道字典（`video / dialogue / subtitle`）的一致性。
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

test('时间线：界面新建草稿并冻结，冻结后不再给冻结入口', async ({ page, request }) => {
  // 时间线只允许在后期制作阶段建，先用接口把自建项目推到该阶段。
  const api = new Api(request, await login(request))
  const { code } = await projectInPost(api)

  const failures = watchServerErrors(page)
  await loginByPage(page)

  const select = page.locator('.tb-project select')
  await expect(select.locator(`option[value="${code}"]`)).toHaveCount(1)

  // 先落到目标页再切项目：切项目会触发重新取数，等分集换成自建项目那一条再点新建，
  // 否则点击可能落在还没刷新的组件上（批量跑时更容易命中）。
  await page.goto('/post/timeline')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await select.selectOption(code)
  await expect(page.locator('.toolbar select option').filter({ hasText: EPISODE_TITLE })).toHaveCount(1)

  await page.getByRole('button', { name: '新建时间线' }).click()
  const dialog = page.locator('.modal').first()
  await expect(dialog).toBeVisible()
  // 轨道由该集镜头自动铺好，界面只需要选集、时基与时长。
  await dialog.getByLabel('时长（秒）').fill('30')
  await dialog.getByLabel('备注').fill('界面端到端：新建时间线草稿')
  await dialog.getByRole('button', { name: '创建草稿' }).click()
  await expect(page.locator('.toast').filter({ hasText: '草稿已创建' })).toBeVisible()

  // 列表首行即新草稿：3 条轨（video / dialogue / subtitle）与「编辑中」状态。
  const firstRow = page.locator('tbody tr').first()
  await expect(firstRow).toContainText('编辑中')
  await expect(firstRow).toContainText('30 秒')
  await firstRow.click()
  const drawer = page.locator('.drawer').first()
  await expect(drawer).toBeVisible()
  await drawer.getByRole('button', { name: '冻结版本' }).click()
  await page.locator('.modal-backdrop').getByRole('button', { name: '确认' }).click()
  await expect(page.locator('.toast').filter({ hasText: '已冻结' })).toBeVisible()
  await expect(drawer.getByRole('button', { name: '冻结版本' })).toHaveCount(0)
  expect(failures).toEqual([])
})
