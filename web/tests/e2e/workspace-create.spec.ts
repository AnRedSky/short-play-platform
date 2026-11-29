import { expect, test } from '@playwright/test'

const ENTRY = '/workspace/create?project=SP-26031&ep=17&stage=script&step=task'

test.describe('项目工作台制作流程', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/home')
    await page.evaluate(() => {
      localStorage.setItem('sp_studio_identity', 'i-owner')
      localStorage.removeItem('sp_create_edits_v1')
    })
  })

  test('旧驾驶舱地址重定向到项目工作台，制作区都在一屏内', async ({ page }) => {
    await page.goto('/projects/workflow?project=SP-26031&ep=17')

    await expect(page).toHaveURL(/\/workspace\/create/)
    await expect(page.locator('.create-page')).toBeVisible()
    for (const selector of ['.project-bar', '.stage-tabs', '.script-flow-nav', '.canvas-area', '.stage-assistant', '.stage-status']) {
      await expect(page.locator(selector)).toBeVisible()
    }
    await expect(page.locator('.stage-assistant')).toContainText('AI 编剧助手')
    await expect(page.locator('.stage-status')).toContainText('第 17 集')
    await expect(page.locator('.sfc-title')).toContainText('创作入口')

    const box = await page.locator('.create-page').boundingBox()
    const viewport = page.viewportSize()
    expect(box).not.toBeNull()
    expect(viewport).not.toBeNull()
    if (box && viewport) {
      expect(Math.round(box.height)).toBeLessThanOrEqual(viewport.height)
    }
  })

  test('旧的独立剧本工作台地址回到项目工作台剧本阶段，不再单独成页', async ({ page }) => {
    await page.goto('/creation/studio?project=SP-26031&ep=17&module=review')

    await expect(page).toHaveURL(/\/workspace\/create/)
    await expect(page).toHaveURL(/stage=script/)
    await expect(page).toHaveURL(/step=review/)
    await expect(page.locator('.stage-tabs')).toBeVisible()
    await expect(page.locator('.script-flow-nav')).toBeVisible()
    await expect(page.locator('.ss-page')).toHaveCount(0)
    await expect(page.locator('.sfc-title')).toContainText('剧本审核')
  })

  test('顶部七个阶段与剧本六区导航都在工作区内切换', async ({ page }) => {
    await page.goto(ENTRY)

    const tabs = page.locator('.stage-tab')
    await expect(tabs).toHaveCount(7)
    await expect(page.locator('.script-flow-nav .sf-step')).toHaveCount(6)
    await expect(page.locator('.sfc-title')).toContainText('创作入口')
    await expect(page.locator('.edit-timeline')).toHaveCount(0)

    const groups: Array<[string, string]> = [
      ['故事创作', '故事创作'],
      ['分集规划', '分集规划'],
      ['分集剧本', '分集剧本'],
      ['剧本审核', '剧本审核'],
      ['剧本定稿', '剧本定稿'],
      ['创作入口', '创作入口'],
    ]
    for (const [label, title] of groups) {
      await page.locator('.sf-step-btn', { hasText: label }).click()
      await expect(page.locator('.sfc-title')).toContainText(title)
      if (label !== '故事创作') await expect(page.locator('.stage-status')).toContainText(label)
    }

    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await expect(page.locator('.sfc-title')).toContainText('故事创作')
    await expect(page.locator('.sfc-story-tabs button')).toHaveCount(5)
    for (const label of ['故事构思', '故事方案', '人物设计', '剧情设计', '剧情状态']) {
      await page.locator('.sfc-story-tabs button', { hasText: label }).click()
      await expect(page.locator('.sfc-story-tabs button.is-on')).toContainText(label)
    }

    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.script-canvas')).toBeVisible()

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

  test('六种创作方式各有启动流程，并落到统一创作主线', async ({ page }) => {
    await page.goto(ENTRY)

    await page.locator('.sf-entry-head').click()
    await expect(page.locator('.sf-entry-item')).toHaveCount(6)
    await expect(page.locator('.sfc-entry-item')).toHaveCount(6)
    await expect(page.locator('.sfc-entry-panel')).toContainText('创作方式')

    const flows: Array<[string, number]> = [
      ['从创意开始', 3],
      ['从故事开始', 3],
      ['从已有剧本开始', 4],
      ['从小说或改编开始', 4],
      ['从创作模板开始', 4],
      ['智能从零构思', 4],
    ]
    for (const [label, count] of flows) {
      await page.locator('.sf-entry-item', { hasText: label }).click()
      await expect(page.locator('.sfc-flow-head')).toContainText(label)
      await expect(page.locator('.sfc-flow-steps li')).toHaveCount(count)
      await expect(page.locator('.sfc-entry-item.is-on')).toContainText(label)

      if (label === '从创作模板开始') {
        await expect(page.locator('.sfc-template')).toBeVisible()
        await page.locator('.sfc-template-chip', { hasText: '悬疑反转' }).click()
        await expect(page.locator('.sfc-template-chip.is-on')).toContainText('悬疑反转')
        await expect(page.locator('.sfc-flow-steps li').first()).toHaveClass(/is-done/)
      }
    }

    await page.locator('.sf-entry-item', { hasText: '从已有剧本开始' }).click()
    await expect(page.locator('.sfc-flow-head')).toContainText('从已有剧本开始')
    await page.locator('.sfc-flow-foot .sfc-link').click()
    await expect(page.locator('.sfc-title')).toContainText('分集剧本')
    await expect(page).toHaveURL(/step=script/)

    await page.locator('.sf-entry-item', { hasText: '智能从零构思' }).click()
    await expect(page.locator('.sfc-title')).toContainText('创作入口')
    await page.locator('.sfc-flow-foot .sfc-link').click()
    await expect(page.locator('.sfc-title')).toContainText('故事创作')
    await expect(page.locator('.sfc-story-tabs button.is-on')).toContainText('故事构思')
    await expect(page).toHaveURL(/step=idea/)
  })

  test('手动编辑立即生效，智能生成先出草稿再应用', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '故事构思' }).click()

    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    await expect(page.locator('.ce-panel')).toBeVisible()
    const premise = `测试创意：${Date.now()} 的一封旧信`
    await page.locator('.ce-field textarea').first().fill(premise)
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()

    await expect(page.locator('.sfc-brief.is-local')).toContainText('测试创意')
    await expect(page.locator('.ce-panel')).toHaveCount(0)

    await page.locator('.sfc-action', { hasText: '智能生成' }).click()
    await expect(page.locator('.ce-source-badge')).toContainText('智能草稿')
    await expect(page.locator('.ce-field textarea').first()).not.toHaveValue(premise)
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()
    await expect(page.locator('.toast').last()).toContainText('已生成创作简报')
  })

  test('人物与剧情场次都能手动修改并回写当前视图', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '人物设计' }).click()
    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    await page.locator('.ce-field textarea').nth(2).fill('测试外观：短发、深灰风衣、右手旧疤')
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()
    await expect(page.locator('.sfc-cast').first()).toContainText('测试外观')

    await page.locator('.sfc-story-tabs button', { hasText: '剧情设计' }).click()
    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    await page.locator('.ce-field textarea').first().fill('测试场次动作：主角把旧信放回信箱')
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()
    await expect(page.locator('.sfc-beats').first()).toContainText('测试场次动作')
  })

  test('改台词进入未保存态，保存后回到已保存', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.pb-save')).toContainText('已保存')

    await page.locator('.line-block .line-summary').first().click()
    await page.locator('.line-edit textarea').nth(1).fill('「这封信不该在你手上。」（回归测试）')
    await expect(page.locator('.pb-save')).toContainText('未保存')

    await page.locator('.pb-right button', { hasText: '保存' }).click()
    await expect(page.locator('.pb-save')).toContainText('已保存')
  })

  test('创作引导用同一审计口径定位下一步，并能直接打开对应编辑', async ({ page }) => {
    await page.goto('/workspace/create?project=SP-26028&ep=1&stage=script&step=task')

    const nav = page.locator('.sf-progress')
    const guide = page.locator('.sfc-guide')
    await expect(nav).toContainText('下一步：故事创作')
    await expect(page.locator('.sfc-guide-next')).toContainText('人物设计')
    const navText = (await nav.innerText()).match(/(\d+)%/)?.[1]
    const guideText = (await guide.innerText()).match(/(\d+)%/)?.[1]
    expect(navText).toBeTruthy()
    expect(guideText).toBe(navText)
    await expect(page.locator('.sfc-guide-next')).toContainText('核心人物至少 2 人')

    await page.locator('.sfc-guide-actions .sfc-action.is-primary', { hasText: '智能补齐' }).click()
    await expect(page.locator('.ce-panel')).toBeVisible()
    await expect(page.locator('.ce-panel h3')).toContainText('编辑人物档案')
    await expect(page.locator('.ce-source-badge')).toContainText('智能草稿')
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


