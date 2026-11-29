import { expect, test } from '@playwright/test'

test.describe('剧本创作工作台模块切换', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/workspace/home')
    await page.evaluate(() => {
      localStorage.setItem('sp_studio_identity', 'i-owner')
      localStorage.removeItem('sp_script_studio_v1')
    })
    await page.goto('/creation/studio')
    await expect(page.locator('.ss-content')).toBeVisible()
  })

  test('左侧导航与地址深链都真实替换中央工作区', async ({ page }) => {
    await expect(page.locator('.ss-module-title')).toContainText('创作任务')

    await page.locator('.ss-flow-main', { hasText: '分集剧本' }).click()
    await expect(page.locator('.ss-module-title')).toContainText('分集剧本')
    await expect(page.locator('.ss-flow-main[aria-current="page"]')).toContainText('分集剧本')

    await page.locator('.ss-flow-main', { hasText: '剧本审核' }).click()
    await expect(page.locator('.ss-module-title')).toContainText('剧本审核')
    await expect(page.locator('.ss-content')).toContainText('全剧综合')

    await page.evaluate(() => {
      history.pushState({}, '', '/creation/studio?module=manage')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.locator('.ss-module-title')).toContainText('创作管理')
    await expect(page.locator('.ss-content')).toContainText('版本台账')

    await page.evaluate(() => {
      history.pushState({}, '', '/creation/studio')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.locator('.ss-module-title')).toContainText('创作任务')
  })

  test('顶部版本、审核、定稿打开抽屉时中央模块同步切换', async ({ page }) => {
    const cases = [
      { button: '版本', module: '创作管理', drawer: '版本管理' },
      { button: '审核', module: '剧本审核', drawer: '剧本审核' },
      { button: '定稿', module: '剧本定稿', drawer: '定稿交付' },
    ]
    for (const item of cases) {
      await page.locator('.ss-top-actions button', { hasText: item.button }).click()
      await expect(page.locator('.ss-module-title')).toContainText(item.module)
      await expect(page.locator('.drawer .card-title')).toContainText(item.drawer)
      await page.locator('.drawer button[aria-label="关闭抽屉"]').click()
    }
  })

  test('顶部创作进度中的阶段可直接跳到对应模块', async ({ page }) => {
    await page.locator('.ss-progress-widget').click()
    const stage = page.locator('.ss-stage-row', { hasText: '分集剧本' })
    await expect(stage).toBeVisible()
    await stage.click()
    await expect(page.locator('.ss-module-title')).toContainText('分集剧本')
    await expect(page.locator('.drawer')).toHaveCount(0)
  })

  test('左侧导航按十步主线组织并可直接进入单集', async ({ page }) => {
    await expect(page.locator('.ss-flow-main')).toHaveCount(10)
    await expect(page.locator('.ss-flow-main').nth(0)).toContainText('创作任务')
    await expect(page.locator('.ss-flow-main').nth(9)).toContainText('剧本定稿')
    await expect(page.locator('.ss-entry-mini-item')).toHaveCount(6)

    await page.locator('.ss-flow-main', { hasText: '分集剧本' }).click()
    await expect(page.locator('.ss-ep-item')).toHaveCount(16)
    await page.locator('.ss-ep-item', { hasText: '03' }).click()
    await expect(page.locator('.ss-module-title')).toContainText('分集剧本')
    await expect(page.locator('.ss-ep-item.is-active')).toContainText('03')
  })

  test('切换模块后中央工作区回到顶部', async ({ page }) => {
    await page.locator('.ss-manage-row', { hasText: '创作记录' }).click()
    await expect(page.locator('.ss-module-title')).toContainText('创作管理')
    await page.locator('.ss-content').evaluate((el) => { el.scrollTop = el.scrollHeight })
    expect(await page.locator('.ss-content').evaluate((el) => el.scrollTop)).toBeGreaterThan(0)

    await page.locator('.ss-flow-main', { hasText: '分集规划' }).click()
    await expect(page.locator('.ss-module-title')).toContainText('分集规划')
    await expect.poll(() => page.locator('.ss-content').evaluate((el) => el.scrollTop)).toBe(0)
  })
})
