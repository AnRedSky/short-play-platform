import { expect, test } from '@playwright/test'

const ENTRY = '/workspace/create?project=SP-26031&ep=17'

test.describe('创作工作台五区', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/home')
    await page.evaluate(() => {
      localStorage.setItem('sp_studio_identity', 'i-owner')
      localStorage.removeItem('sp_create_edits_v1')
    })
  })

  test('旧驾驶舱地址重定向到创作工作台，五区都在一屏内', async ({ page }) => {
    await page.goto('/projects/workflow?project=SP-26031&ep=17')

    await expect(page).toHaveURL(/\/workspace\/create/)
    await expect(page.locator('.create-page')).toBeVisible()
    for (const selector of ['.project-bar', '.stage-tabs', '.work-nav', '.canvas-area', '.stage-assistant', '.stage-status']) {
      await expect(page.locator(selector)).toBeVisible()
    }
    await expect(page.locator('.stage-assistant')).toContainText('AI 编剧助手')
    await expect(page.locator('.stage-status')).toContainText('第 17 集')

    const box = await page.locator('.create-page').boundingBox()
    const viewport = page.viewportSize()
    expect(box).not.toBeNull()
    expect(viewport).not.toBeNull()
    if (box && viewport) {
      expect(Math.round(box.height)).toBeLessThanOrEqual(viewport.height)
    }
  })

  test('顶部七个阶段、左侧流程步骤随之切换，剪辑阶段才出现时间线', async ({ page }) => {
    await page.goto(ENTRY)

    const tabs = page.locator('.stage-tab')
    await expect(tabs).toHaveCount(7)
    await expect(page.locator('.work-nav .wn-item')).toHaveCount(3)
    await expect(page.locator('.edit-timeline')).toHaveCount(0)

    await tabs.filter({ hasText: '分镜设计' }).click()
    await expect(page.locator('.canvas-title')).toContainText('分镜设计')
    await expect(page.locator('.work-nav .wn-item')).toHaveCount(3)
    await expect(page.locator('.stage-assistant')).toContainText('AI 分镜助手')
    await expect(page.locator('.stage-status')).toContainText('分镜设计')
    expect(await page.locator('.shot-card').count()).toBeGreaterThan(0)

    await page.locator('.wn-item', { hasText: '镜头属性' }).click()
    await expect(page.locator('.canvas-title')).toContainText('镜头属性')

    await tabs.filter({ hasText: '剪辑与合成' }).click()
    await expect(page.locator('.canvas-title')).toContainText('剪辑与合成')
    await expect(page.locator('.wn-item')).toHaveCount(4)
    await expect(page.locator('.stage-assistant')).toContainText('AI 剪辑助手')
    await expect(page.locator('.stage-status')).toContainText('剪辑与合成')
    expect(await page.locator('.clip-list li').count()).toBeGreaterThan(0)

    const timeline = page.locator('.edit-timeline')
    await expect(timeline).toBeVisible()
    for (const track of ['视频轨', '对白轨', '音乐轨', '字幕轨']) {
      await expect(timeline).toContainText(track)
    }
  })

  test('改台词进入未保存态，保存后回到已保存', async ({ page }) => {
    await page.goto(ENTRY)
    await expect(page.locator('.pb-save')).toContainText('已保存')

    await page.locator('.line-block .line-summary').first().click()
    await page.locator('.line-edit textarea').nth(1).fill('「这封信不该在你手上。」（回归测试）')
    await expect(page.locator('.pb-save')).toContainText('未保存')

    await page.locator('.pb-right button', { hasText: '保存' }).click()
    await expect(page.locator('.pb-save')).toContainText('已保存')
  })

  test('窄屏下资源面板转为抽屉', async ({ page }) => {
    await page.setViewportSize({ width: 960, height: 900 })
    await page.goto(ENTRY)
    await page.locator('.pb-panel').click()

    const panel = page.locator('.resource-panel')
    await expect(panel).toBeVisible()
    const box = await panel.boundingBox()
    expect(box).not.toBeNull()
    if (box) expect(box.x).toBeLessThan(960)
  })
})
