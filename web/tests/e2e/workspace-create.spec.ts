import { expect, test, type Page } from '@playwright/test'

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
    await expect(page.locator('.sfc-title')).toContainText('创作首页')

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
    await expect(page.locator('.sfc-title')).toContainText('创作首页')
    await expect(page.locator('.edit-timeline')).toHaveCount(0)

    const groups: Array<[string, string]> = [
      ['创作首页', '创作首页'],
      ['故事创作', '故事创作'],
      ['分集规划', '分集规划'],
      ['分集剧本', '分集剧本'],
      ['剧本审核', '剧本审核'],
      ['剧本定稿', '剧本定稿'],
    ]
    for (const [label, title] of groups) {
      await page.locator('.sf-step-btn', { hasText: label }).click()
      await expect(page.locator('.sfc-title')).toContainText(title)
      if (label !== '故事创作' && label !== '创作首页') await expect(page.locator('.stage-status')).toContainText(label)
    }

    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await expect(page.locator('.sfc-title')).toContainText('故事创作')
    await expect(page.locator('.sfc-story-tabs button:not(.sfc-story-back)')).toHaveCount(7)
    for (const label of ['故事概述', '故事主线', '人物体系', '人物关系', '关键事件', '结局', '创作规划']) {
      await page.locator('.sfc-story-tabs button', { hasText: label }).click()
      await expect(page.locator('.sfc-story-tabs button.is-on')).toContainText(label)
    }

    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.sde')).toBeVisible()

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

  test('两个创作入口各含两种方式，导入内容按完整度落到对应工作区', async ({ page }) => {
    await page.goto(ENTRY)

    await expect(page.locator('.sfc-entry-item')).toHaveCount(2)
    await expect(page.locator('.sfc-entry-panel')).toContainText('创作入口')

    await page.locator('.sfc-entry-item', { hasText: '从创意开始' }).click()
    await expect(page.locator('.sfc-choice-item')).toHaveCount(2)
    await expect(page.locator('.sfc-choice-item').first()).toContainText('我有一个创意')
    await expect(page.locator('.sfc-choice-item').nth(1)).toContainText('帮我构思一个故事')
    await expect(page.locator('.sfc-flow-head')).toContainText('从创意开始')

    await page.locator('.sfc-choice-item', { hasText: '我有一个创意' }).click()
    await page.locator('.sfc-entry-textarea').fill('一个总替别人写信的女孩，收到了一封写给自己的旧信。')
    await page.locator('.sfc-entry-actions', { hasText: '生成故事创意方案' }).getByRole('button', { name: '生成故事创意方案' }).click()
    await expect(page.locator('.sfc-entry-result')).toContainText('故事创意方案')
    await expect(page.locator('.sfc-entry-result')).toContainText('替别人写信')
    await page.getByRole('button', { name: '生成三套故事方向' }).click()
    await expect(page.locator('.sfc-direction')).toContainText('故事方向确认')
    await expect(page.locator('.sfc-direction-card')).toHaveCount(3)
    await page.locator('.sfc-direction-card').first().click()
    await expect(page.locator('.sfc-plan-preview')).toContainText('故事方案已生成')
    await expect(page.locator('.sfc-plan-preview')).toContainText('世界观与背景')
    await page.locator('.sfc-plan-preview .sfc-action', { hasText: '生成故事方案并进入' }).click()
    await expect(page.locator('.sfc-title')).toContainText('故事创作')
    await expect(page).toHaveURL(/step=story/)
    await expect(page.locator('.sfc-facts').filter({ hasText: '背景设定' }).first()).toContainText('围绕')

    await page.locator('.sf-step-btn', { hasText: '创作首页' }).click()
    await page.locator('.sfc-entry-item', { hasText: '从已有内容开始' }).click()
    await expect(page.locator('.sfc-choice-item', { hasText: '导入故事' })).toBeVisible()
    await expect(page.locator('.sfc-choice-item', { hasText: '导入剧本' })).toBeVisible()
    await page.locator('.sfc-choice-item', { hasText: '导入故事' }).click()
    await page.locator('.sfc-file').setInputFiles({
      name: '雾城来信-故事梗概.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('雾城连续下了七天雨。林晚替陌生人写信，却在邮局遇见一封写给自己的旧信。她顺着信里的地址找到周屿，发现母亲当年的失踪与这座城的旧案有关。两人一边追查，一边在彼此身上看到自己不愿承认的部分。故事最终落在一次公开对峙和一次迟到的和解。'),
    })
    await expect(page.locator('.sfc-upload')).toContainText('雾城来信-故事梗概.txt')
    await page.getByRole('button', { name: '分析内容完整度' }).click()
    await expect(page.locator('.sfc-import-result')).toContainText('识别为「故事内容」')
    await page.getByRole('button', { name: '确认分析结果' }).click()
    await expect(page.locator('.sfc-plan-preview')).toContainText('故事改编方案')
    await page.locator('.sfc-plan-preview .sfc-action', { hasText: '进入故事创作' }).click()
    await expect(page.locator('.sfc-title')).toContainText('故事创作')

    await page.locator('.sf-step-btn', { hasText: '创作首页' }).click()
    await page.locator('.sfc-entry-item', { hasText: '从已有内容开始' }).click()
    await page.locator('.sfc-choice-item', { hasText: '导入剧本' }).click()
    const script = [
      '第1集 雾夜来信', '内景 咖啡馆 夜', '林晚：你终于来了。', '周屿：我来拿回那封信。', '林晚：信不是我写的。',
      '第2集 旧地址', '外景 旧公寓 日', '林晚：门牌号对不上。', '周屿：对不上才是线索。', '林晚：你在骗我。',
      '第3集 公开对峙', '内景 邮局 日', '周屿：当众打开它。', '林晚：你会后悔。', '周屿：我已经后悔了。',
    ].join('\n')
    await page.locator('.sfc-file').setInputFiles({ name: '雾城来信-已有剧本.txt', mimeType: 'text/plain', buffer: Buffer.from(script) })
    await page.getByRole('button', { name: '分析内容完整度' }).click()
    await expect(page.locator('.sfc-import-result')).toContainText('识别为「结构化剧本」')
    await expect(page.locator('.sfc-import-result')).toContainText('识别 3 个集次标记')
    await page.getByRole('button', { name: '确认分析结果' }).click()
    await expect(page.locator('.sfc-plan-preview')).toContainText('剧本续写与优化方案')
    await page.locator('.sfc-plan-preview .sfc-action', { hasText: '进入分集剧本' }).click()
    await expect(page.locator('.sfc-title')).toContainText('分集剧本')
    await expect(page).toHaveURL(/step=script/)

    await page.locator('.sf-step-btn', { hasText: '创作首页' }).click()
    await page.locator('.sfc-entry-item', { hasText: '从已有内容开始' }).click()
    await page.locator('.sfc-choice-item', { hasText: '导入故事' }).click()
    const outline = [
      '第1集 雨夜来客', '内景 旧书店 夜', '林晚：这封信是谁送来的？', '周屿：一个不该出现的人。',
      '第2集 对不上的门牌', '外景 旧公寓 日', '林晚：门牌号对不上。', '周屿：对不上才是线索。',
    ].join('\n')
    await page.locator('.sfc-file').setInputFiles({ name: '雾城来信-分集框架.txt', mimeType: 'text/plain', buffer: Buffer.from(outline) })
    await page.getByRole('button', { name: '分析内容完整度' }).click()
    await expect(page.locator('.sfc-import-result')).toContainText('识别为「分集框架」')
    await page.getByRole('button', { name: '确认分析结果' }).click()
    await expect(page.locator('.sfc-plan-preview')).toContainText('故事改编方案')
    await page.locator('.sfc-plan-preview .sfc-action', { hasText: '进入分集规划' }).click()
    await expect(page.locator('.sfc-title')).toContainText('分集规划')
    await expect(page).toHaveURL(/step=episode/)
  })

  test('手动编辑立即生效，智能生成先出草稿再应用', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '故事概述' }).click()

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

  test('故事方案补齐事件与关系后过门禁，确认即生成正式版本', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '故事主线' }).click()
    await expect(page.locator('.sfc-action.is-primary', { hasText: '确认故事方案' })).toBeDisabled()

    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    await page.locator('.ce-field').filter({ hasText: '关键事件' }).locator('textarea').fill('第 1 集：雨夜错认。\n第 6 集：信件与旧案对上。')
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()

    await page.locator('.sfc-story-tabs button', { hasText: '人物关系' }).click()
    await page.locator('.sfc-mini', { hasText: '新增关系' }).click()
    const relation = page.locator('.sfc-relation-card').first().locator('input')
    await relation.nth(0).fill('林默')
    await relation.nth(1).fill('周岚')
    await relation.nth(2).fill('旧友 / 对手')
    await relation.nth(3).fill('3')

    await page.locator('.sfc-story-tabs button', { hasText: '故事主线' }).click()
    const confirm = page.locator('.sfc-action.is-primary', { hasText: '确认故事方案' })
    await expect(confirm).toBeEnabled()
    await confirm.click()
    await page.getByRole('button', { name: '确认', exact: true }).click()
    await expect(page.locator('.sfc-badge')).toContainText('方案已确认')
    await expect(page.locator('.toast').last()).toContainText('故事方案已确认')
    await expect(page.locator('.sfc-action.is-primary', { hasText: '重新确认故事方案' })).toBeVisible()
  })

  test('人物可新增与删除，档案与工作区同步刷新', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '人物体系' }).click()
    await page.locator('.sfc-mini', { hasText: '新增人物' }).click()
    await page.locator('#dlg-name').fill('回归测试人物')
    await page.locator('#dlg-role').fill('关键配角')
    await page.locator('#dlg-goal').fill('找回被销毁的名单')
    await page.locator('.modal .btn.primary').click()
    await expect(page.locator('.toast').last()).toContainText('人物「回归测试人物」已建立')
    await expect(page.locator('.sfc-cast', { hasText: '回归测试人物' })).toBeVisible()

    await page.locator('.sfc-cast', { hasText: '回归测试人物' }).locator('.sfc-cast-del').click()
    await page.getByRole('button', { name: '确认', exact: true }).click()
    await expect(page.locator('.toast').last()).toContainText('人物「回归测试人物」已删除')
    await expect(page.locator('.sfc-cast', { hasText: '回归测试人物' })).toHaveCount(0)
  })

  test('人物与关键事件都能手动修改并回写当前视图', async ({ page }) => {    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '人物体系' }).click()
    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    const identity = page.locator('.ce-field').filter({ hasText: '身份与职业' }).locator('textarea')
    await identity.fill('测试身份：旧城邮局档案员')
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()
    await expect(page.locator('.sfc-cast').first()).toContainText('测试身份')

    await page.locator('.sfc-story-tabs button', { hasText: '关键事件' }).click()
    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    await page.locator('.ce-field textarea').first().fill('测试场次动作：主角把旧信放回信箱')
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()
    await expect(page.locator('.sfc-beats').first()).toContainText('测试场次动作')
  })

  test('改台词进入未保存态，保存后回到已保存', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.pb-save')).toContainText('已保存')

    await page.locator('.sfc-tabs button', { hasText: '台词校对' }).click()
    await page.locator('.line-block .line-summary').first().click()
    await page.locator('.line-edit textarea').first().fill('「这封信不该在你手上。」（回归测试）')
    await expect(page.locator('.pb-save')).toContainText('未保存')

    await page.locator('.pb-right button', { hasText: '保存' }).click()
    await expect(page.locator('.pb-save')).toContainText('已保存')
  })

  test('结构化正文支持新增场次与对白，并自动保存到工作区', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.sde')).toBeVisible()
    const before = await page.locator('.sde-scene').count()

    await page.locator('.sde-btn', { hasText: '新增场次' }).click()
    const dialog = page.locator('.sde-modal', { hasText: '新增场次' })
    await expect(dialog).toBeVisible()
    await dialog.locator('.sde-form input').first().fill('回归测试 · 旧城邮局')
    await dialog.locator('.sde-form .is-wide input').fill('测试场次目标：把信交回柜台')
    await dialog.locator('.sde-cast select').selectOption({ index: 1 })
    await dialog.locator('.sde-btn', { hasText: '创建场次' }).click()

    await expect(page.locator('.sde-scene')).toHaveCount(before + 1)
    await page.locator('.sde-scene').last().click()
    await expect(page.locator('.sde-goal input')).toHaveValue('测试场次目标：把信交回柜台')
    await page.locator('.sde-add', { hasText: '人物对白' }).click()
    await page.locator('.sde-block textarea').last().fill('「这封信应该留在这里。」')
    await expect(page.locator('.sde-save')).toContainText('已保存')

    await page.reload()
    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.sde-scene', { hasText: '回归测试 · 旧城邮局' })).toBeVisible()
    await page.locator('.sde-scene', { hasText: '回归测试 · 旧城邮局' }).click()
    await expect(page.locator('.sde-block textarea').last()).toHaveValue('「这封信应该留在这里。」')
  })

  test('分集剧本可生成场次结构、逐场生成，并在局部重写时保留原文', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.sde')).toBeVisible()

    await page.locator('.sde-btn', { hasText: '生成场次结构' }).click()
    const candidate = page.locator('.sde-modal', { hasText: '场次结构候选' })
    await expect(candidate).toContainText('场次结构候选')
    await expect(candidate.locator('.sde-preview article')).toHaveCount(4)
    await candidate.locator('.sde-btn', { hasText: '采用' }).click()
    await expect(page.locator('.sde-structure')).toContainText('场次结构已确认')
    await expect(page.locator('.sde-scene')).toHaveCount(4)
    await expect(page.locator('.toast').last()).toContainText('场次结构版本')

    await page.locator('.sde-scene').first().click()
    const original = await page.locator('.sde-block textarea').first().inputValue()
    await page.locator('.sde-btn', { hasText: '逐场生成' }).click()
    const contentCandidate = page.locator('.sde-modal', { hasText: '逐场生成' })
    await expect(contentCandidate).toContainText('只重写本场内容')
    await contentCandidate.locator('.sde-btn', { hasText: '采用' }).click()
    await expect(page.locator('.sde-block')).toHaveCount(8)
    await expect(page.locator('.sde-save')).toContainText('已保存')

    const rewritten = await page.locator('.sde-block textarea').first().inputValue()
    expect(rewritten).not.toBe(original)
    await page.locator('.sde-block').first().locator('em', { hasText: '重写' }).click()
    const rewriteCandidate = page.locator('.sde-modal', { hasText: '局部重写候选' })
    await expect(rewriteCandidate).toContainText('改前')
    await expect(rewriteCandidate).toContainText('改后')
    await rewriteCandidate.locator('.sde-btn', { hasText: '恢复原内容' }).click()
    await expect(page.locator('.sde-block textarea').first()).toHaveValue(rewritten)

    await page.locator('.sde-block').first().locator('em', { hasText: '扩写' }).click()
    await expect(page.locator('.sde-modal')).toContainText('动作扩写候选')
    await page.locator('.sde-modal .sde-btn', { hasText: '继续修改' }).click()
    await expect(page.locator('.sde-modal')).toContainText('动作扩写候选')
    await page.locator('.sde-modal .sde-btn', { hasText: '放弃' }).click()
    await expect(page.locator('.sde-block textarea').first()).toHaveValue(rewritten)
  })

  test('改场次进入未保存态，切集前弹窗可保存后切换', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.sde')).toBeVisible()

    await page.locator('.sde-scene').first().click()
    await page.locator('.sde-goal input').fill('切集拦截测试目标')
    await expect(page.locator('.sde-save')).toContainText('存在未保存修改')

    await page.locator('.pb-episode select').selectOption('18')
    const guard = page.locator('.guard')
    await expect(guard).toContainText('还有未保存修改')
    await guard.locator('.guard-btn', { hasText: '取消' }).click()
    await expect(page.locator('.guard')).toHaveCount(0)
    await expect(page.locator('.sde-goal input')).toHaveValue('切集拦截测试目标')

    await page.locator('.pb-episode select').selectOption('18')
    await page.locator('.guard .guard-btn', { hasText: '保存并切换' }).click()
    await expect(page.locator('.pb-episode select')).toHaveValue('18')

    await page.locator('.pb-episode select').selectOption('17')
    await expect(page.locator('.sde-goal input')).toHaveValue('切集拦截测试目标')
  })

  test('创作引导用同一审计口径定位下一步，并能直接打开对应编辑', async ({ page }) => {
    await page.goto('/workspace/create?project=SP-26028&ep=1&stage=script&step=task')

    const nav = page.locator('.sf-progress')
    const guide = page.locator('.sfc-guide')
    await expect(nav).toContainText('下一步：故事创作')
    await expect(page.locator('.sfc-guide-next')).toContainText('故事创作')
    const navText = (await nav.innerText()).match(/(\d+)%/)?.[1]
    const guideText = (await guide.innerText()).match(/(\d+)%/)?.[1]
    expect(navText).toBeTruthy()
    expect(guideText).toBe(navText)
    await expect(page.locator('.sfc-guide-next')).toContainText('一句话故事')

    await page.locator('.sfc-guide-actions .sfc-action.is-primary', { hasText: '智能补齐' }).click()
    await expect(page.locator('.ce-panel')).toBeVisible()
    await expect(page.locator('.ce-panel h3')).toContainText('编辑故事方案')
    await expect(page.locator('.ce-source-badge')).toContainText('智能草稿')
  })

  test('分集规划可生成候选、拆成 25 集再并回 24 集，确认后才开放分集剧本', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '分集规划' }).click()
    await expect(page.locator('.epb')).toBeVisible()
    await expect(page.locator('.epb-structure-item')).toHaveCount(7)
    await expect(page.locator('.epb-episode')).toHaveCount(24)

    await page.locator('.epb-btn', { hasText: 'AI 生成全剧分集规划' }).click()
    await expect(page.locator('.epb-modal')).toContainText('全剧分集规划候选')
    await expect(page.locator('.epb-modal')).toContainText('24 集')
    await page.locator('.epb-modal .epb-btn', { hasText: '应用候选' }).click()
    await expect(page.locator('.epb-episode')).toHaveCount(24)

    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.toast').last()).toContainText('分集规划尚未确认')
    await expect(page.locator('.sfc-title')).toContainText('分集规划')

    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=script')
    await expect(page.locator('.sfc-plan-lock')).toContainText('分集规划尚未确认')
    await page.locator('.sfc-plan-lock .sfc-action').click()
    await expect(page.locator('.sfc-title')).toContainText('分集规划')

    await page.locator('.epb-btn', { hasText: '拆分本集' }).click()
    await expect(page.locator('.epb-modal')).toContainText('拆分第 17 集：24 → 25 集')
    await expect(page.locator('.epb-modal')).toContainText('对前后集的影响')
    await page.locator('.epb-modal .epb-btn', { hasText: '确认调整' }).click()
    await expect(page.locator('.epb-episode')).toHaveCount(25)
    await expect(page.locator('.epb-title-row .pill', { hasText: '25 集' })).toBeVisible()

    await page.locator('.epb-btn', { hasText: '合并当前集与下一集' }).click()
    await expect(page.locator('.epb-modal')).toContainText('合并第 17、18 集：25 → 24 集')
    await page.locator('.epb-modal .epb-btn', { hasText: '确认调整' }).click()
    await expect(page.locator('.epb-episode')).toHaveCount(24)

    await page.locator('.epb-btn', { hasText: '确认分集规划' }).click()
    const confirmModal = page.locator('.epb-modal', { hasText: '确认分集规划' })
    await expect(confirmModal).toContainText('总集数')
    await expect(confirmModal).toContainText('剧情节奏')
    await expect(confirmModal).toContainText('结局安排')
    await confirmModal.locator('.epb-btn', { hasText: '确认全部分集' }).click()
    await expect(page.locator('.toast').last()).toContainText('分集规划已确认，共 24 集')
    await expect(page.locator('.epb-state')).toContainText('分集大纲已确认')

    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await expect(page.locator('.sde')).toBeVisible()
    await expect(page.locator('.sfc-title')).toContainText('分集剧本')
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

  async function seedReviewDraft(page: Page) {
    await page.goto('/home')
    await page.evaluate(() => {
      const scenes = [
        {
          id: 'sc-1701',
          no: '01',
          location: '旧邮局 · 柜台',
          space: '内景',
          time: '夜',
          chars: ['顾沉', '苏眠'],
          goal: '',
          blocks: [
            { id: 'b-1', type: 'behavior', speaker: '', tone: '', text: '顾沉把灯拨暗，指尖沿着退信条来回摩挲。' },
            { id: 'b-2', type: 'dialogue', speaker: '苏眠', tone: '压得很低', text: '这封信三年前就该跟着她一起消失了。' },
          ],
        },
      ]
      const doc = { scenes, structureConfirmed: '2026-11-28 21:40' }
      const content = {
        story: {
          oneLine: '一封退回的匿名信让顾沉确认妹妹还活着。',
          synopsis: '顾沉接手零城旧邮局第三个月，退信里出现妹妹的笔迹。',
          theme: '真相需要有人付出代价才成立。',
          background: '南方旧城的邮局与天台共用一个投递网络。',
          mainline: '顾沉从追一封退信开始，逐步失去对苏眠的信任。',
          conflict: '顾沉要找回妹妹，苏眠要保住十年前的秘密。',
          ending: '顾沉拆开最后一封信，与苏眠决裂。',
          relations: '顾沉—苏眠：旧日同伴，表面同盟、暗中试探。',
        },
        'script.17': { doc: JSON.stringify(doc) },
      }
      const store = {
        'SP-26031': {
          version: 2,
          projectId: 'SP-26031',
          entry: 'idea',
          choice: 'spark',
          content,
          updatedAt: new Date().toISOString(),
        },
      }
      localStorage.setItem('sp_script_workspace_v2', JSON.stringify(store))
    })
  }

  test('审核区分全剧与单集，问题定位到场次，采纳建议先出候选再落到正文', async ({ page }) => {
    await seedReviewDraft(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=review')
    await expect(page.locator('.rvb')).toBeVisible()
    await expect(page.locator('.rvb-scope > button')).toHaveCount(6)
    await expect(page.locator('.rvb-kpis article').first()).toContainText('全 24 集')

    await page.locator('.rvb-modes button', { hasText: '单集审核' }).click()
    await expect(page.locator('.rvb-modes button.is-on')).toHaveText('单集审核')
    await expect(page.locator('.rvb-kpis article').first()).toContainText('第 17 集')

    await page.locator('.rvb-filters button', { hasText: '仅严重' }).click()
    await expect(page.locator('.rvb-filters button.is-on')).toHaveText('仅严重')
    const shown = await page.locator('.rvb-issue').count()
    const severe = await page.locator('.rvb-issue.is-severe').count()
    expect(shown).toBeGreaterThan(0)
    expect(shown).toBe(severe)
    await page.locator('.rvb-filters button', { hasText: '全部' }).click()

    await page.locator('.rvb-issue', { hasText: '没有场次目标' }).first().click()
    await expect(page.locator('.rvb-detail')).toContainText('场次')
    await expect(page.locator('.rvb-locate')).toContainText('旧邮局 · 柜台')
    await expect(page.locator('.rvb-locate')).toContainText('本场还没有场次目标')

    await page.locator('.rvb-btn', { hasText: '采纳建议' }).click()
    await expect(page.locator('.rvb-candidate')).toContainText('候选，未采用前不改动正文')
    await expect(page.locator('.rvb-candidate')).toContainText('场次目标改为')
    await page.locator('.rvb-candidate .rvb-btn', { hasText: '采用并标记已处理' }).click()
    await expect(page.locator('.rvb-candidate')).toHaveCount(0)
    await expect(page.locator('.rvb-issue', { hasText: '没有场次目标' })).toHaveCount(0)
    await expect(page.locator('.rvb-scene-head p')).toContainText('不可撤回')
  })

  test('单集审核门禁可核对，退回必须写原因并留下轮次记录', async ({ page }) => {
    await seedReviewDraft(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=review')
    await page.locator('.rvb-modes button', { hasText: '单集审核' }).click()
    await page.locator('.rvb-btn', { hasText: '发起单集审核' }).click()

    const modal = page.locator('.rvb-modal')
    await expect(modal).toBeVisible()
    await expect(modal.locator('.rvb-gate li')).toHaveCount(6)
    await expect(modal).toContainText('剧本结构完整')

    await modal.locator('.rvb-field select').selectOption('退回')
    const submit = modal.locator('.rvb-btn', { hasText: '确认提交' })
    await expect(submit).toBeDisabled()
    await modal.locator('.rvb-field textarea').fill('第 01 场缺场次目标，补齐后再提审核。')
    await expect(submit).toBeEnabled()
    await submit.click()

    await expect(page.locator('.rvb-rounds')).toContainText('第 1 轮')
    await expect(page.locator('.rvb-rounds')).toContainText('退回返工')
    await expect(page.locator('.rvb-rounds')).toContainText('第 01 场缺场次目标')
    await expect(page.locator('.rvb-rounds .rvb-link')).toHaveText('按本轮意见重新检查')
  })

  async function seedFinalReady(page: Page) {
    await page.goto('/home')
    await page.evaluate(() => {
      const docFor = (ep: number) => ({
        scenes: [1, 2].map((no) => ({
          id: `sc-${ep}-${no}`,
          no: String(no).padStart(2, '0'),
          location: ep % 2 === 1 ? '旧邮局 · 柜台' : '旧城区 · 天台',
          space: ep % 2 === 1 ? '内景' : '外景',
          time: '夜',
          chars: ['顾沉', '苏眠'],
          goal: `第 ${ep} 集第 ${no} 场：把顾沉与苏眠的分歧推到台面`,
          blocks: [
            { id: `b-${ep}-${no}-1`, type: 'action', speaker: '', tone: '', text: `顾沉把第 ${ep} 封退信放到柜台上。` },
            { id: `b-${ep}-${no}-2`, type: 'dialogue', speaker: '苏眠', tone: '压低', text: '这封信你打算留到什么时候。' },
          ],
        })),
        structureConfirmed: '2026-11-29 20:10',
      })
      const eps = Array.from({ length: 24 }, (_, index) => index + 1)
      const content: Record<string, Record<string, string>> = {
        story: {
          oneLine: '一封退回的匿名信让顾沉确认妹妹还活着。',
          synopsis: '顾沉接手零城旧邮局第三个月，退信里出现妹妹的笔迹。',
          theme: '真相需要有人付出代价才成立。',
          background: '南方旧城的邮局与天台共用一个投递网络。',
          mainline: '顾沉从追一封退信开始，逐步失去对苏眠的信任。',
          conflict: '顾沉要找回妹妹，苏眠要保住十年前的秘密。',
          ending: '顾沉拆开最后一封信，与苏眠决裂。',
          relations: '顾沉—苏眠：旧日同伴，表面同盟、暗中试探。',
        },
        'story.confirm': { confirmed: '2026-11-26 20:10', version: 'v3', by: '林知远' },
        'episode.confirm': { confirmed: '2026-11-27 21:00', total: '24', by: '林知远' },
        'review.round': {
          items: JSON.stringify([
            {
              id: 'RV-01-full',
              round: 1,
              scope: '全剧',
              episodes: eps,
              result: '通过',
              at: '2026-11-28 22:00',
              by: '林知远',
              total: 0,
              severe: 0,
              handled: 0,
              ignored: 0,
              note: '全剧逐集复核通过',
              version: 'v4',
            },
          ]),
        },
      }
      for (const ep of eps) content[`script.${ep}`] = { doc: JSON.stringify(docFor(ep)) }
      localStorage.setItem(
        'sp_script_workspace_v2',
        JSON.stringify({
          'SP-26031': { version: 2, projectId: 'SP-26031', entry: 'idea', choice: 'spark', content, updatedAt: new Date().toISOString() },
        }),
      )
    })
  }

  test('定稿前六项检查拦住未完成剧本，补齐后才允许确认定稿', async ({ page }) => {
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=deliver')
    await expect(page.locator('.fin')).toBeVisible()
    await expect(page.locator('.fin-checks li')).toHaveCount(6)
    await expect(page.locator('.fin-checks li', { hasText: '剧集已完成' })).toContainText('集有正文')
    await expect(page.locator('.fin-head .fin-btn.is-primary')).toBeDisabled()

    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=deliver')
    await expect(page.locator('.fin-kpis article').nth(2)).toContainText('24/24')
    await expect(page.locator('.fin-checks li.is-ok')).toHaveCount(6)
    await expect(page.locator('.fin-head .fin-btn.is-primary')).toBeEnabled()
  })

  test('定稿弹窗核对版本与场次，确认后留定稿记录并生成正式版本', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=deliver')
    await page.locator('.fin-head .fin-btn.is-primary').click()

    const modal = page.locator('.fin-modal')
    await expect(modal).toBeVisible()
    await expect(modal).toContainText('确认剧本定稿')
    await expect(modal.locator('.fin-facts')).toContainText('v4')
    await expect(modal.locator('.fin-facts')).toContainText('24 集')
    await expect(modal.locator('.fin-facts')).toContainText('48 场')
    await expect(modal.locator('.fin-facts')).toContainText('24/24 集通过')
    await expect(modal.locator('.fin-next')).toContainText('定稿后再修改剧本，必须生成新版本并重新审核')
    await modal.locator('.fin-field textarea').fill('全剧 24 集复核通过，确认定稿。')
    await modal.locator('footer .fin-btn.is-primary').click()

    await expect(page.locator('.fin-records')).toContainText('定稿 · v4')
    await expect(page.locator('.fin-records')).toContainText('24 集 · 48 场')
    await expect(page.locator('.fin-head')).toContainText('已定稿')
    await expect(page.locator('.fin-versions')).toContainText('v4 定稿版本')
  })

  test('生产需求按六类交接，可改描述补说明并确认交接', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=deliver')
    await page.locator('.fin-head .fin-btn.is-primary').click()
    await page.locator('.fin-modal footer .fin-btn.is-primary').click()

    await expect(page.locator('.fin-tabs button')).toHaveCount(6)
    await expect(page.locator('.fin-tabs button', { hasText: '道具' })).toContainText('2')
    await expect(page.locator('.fin-tabs button', { hasText: '服装' })).toContainText('1')

    await page.locator('.fin-tabs button', { hasText: '人物' }).click()
    const first = page.locator('.fin-need').first()
    await expect(first.locator('dt')).toHaveCount(9)
    await first.locator('.fin-desc').fill('顾沉：退休邮差，五十岁上下，旧工装始终同一件。')
    await first.locator('.fin-note textarea').fill('惯用手为左手，递信动作需要一致。')
    await expect(page.locator('.fin-tabs button', { hasText: '人物' })).toContainText('3')

    const handoff = page.locator('.fin-card', { hasText: '生产需求交接' }).locator('.fin-btn.is-primary')
    await expect(handoff).toBeEnabled()
    await handoff.click()
    await expect(page.locator('.fin-modal .fin-checks li')).toHaveCount(6)
    await page.locator('.fin-modal footer .fin-btn.is-primary').click()
    await expect(page.locator('.fin')).toContainText('已交接')
  })

  test('定稿后修改正文形成漂移提示，并可生成新版本', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=deliver')
    await page.locator('.fin-head .fin-btn.is-primary').click()
    await page.locator('.fin-modal footer .fin-btn.is-primary').click()
    await expect(page.locator('.fin-drift')).toHaveCount(0)

    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=script')
    const editor = page.locator('.sde').first()
    await expect(editor).toBeVisible()
    await editor.locator('.sde-block textarea').first().fill('顾沉把第 17 封退信重新封好，放回柜台底层。')
    await editor.locator('.sde-block textarea').first().blur()
    await expect(editor.locator('.sde-save')).toContainText('已保存')

    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=deliver')
    await expect(page.locator('.fin-drift')).toContainText('已不是定稿快照')
    await expect(page.locator('.fin-drift')).toContainText('第 17 集')
    await page.locator('.fin-drift .fin-link').click()
    await expect(page.locator('.fin-versions')).toContainText('定稿后修改版本')
  })

  test('连续性页签按场次列出人物与道具状态，可登记变化并给出检查结论', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=script')
    await page.locator('.sfc-tabs button', { hasText: '连续性与状态' }).click()

    const board = page.locator('.ctb')
    await expect(board).toBeVisible()
    await expect(board.locator('.ctb-kpis article')).toHaveCount(4)
    await expect(board.locator('.ctb-kpis article').nth(0)).toContainText('48')
    await expect(board.locator('.ctb-card', { hasText: '人物状态' })).toContainText('顾沉')

    await page.locator('.ctb-form-grid label', { hasText: '对象名' }).locator('input').fill('顾沉')
    await page.locator('.ctb-form-grid label', { hasText: '变化前' }).locator('input').fill('在岗')
    await page.locator('.ctb-form-grid label', { hasText: '变化后' }).locator('input').fill('离场')
    await page.locator('.ctb-form-grid label', { hasText: '说明' }).locator('input').fill('第 17 集后离开零城')
    await page.locator('.ctb-form button', { hasText: '登记变化' }).click()

    await expect(board.locator('.ctb-tracked')).toContainText('顾沉')
    await expect(board.locator('.ctb-tracked')).toContainText('在岗 → 离场')
    await expect(board.locator('.ctb-issues li').first()).toBeVisible()
    await expect(board.locator('.ctb-issues')).toContainText('已离场')

    await page.reload()
    await page.locator('.sfc-tabs button', { hasText: '连续性与状态' }).click()
    await expect(page.locator('.ctb-tracked')).toContainText('在岗 → 离场')
  })

  test('助手三模式读当前场次上下文，改写结果先进候选再采用', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=script')

    const panel = page.locator('.stage-assistant')
    await expect(panel.locator('.sa-modes button')).toHaveCount(3)
    await expect(panel.locator('.sa-chips')).toContainText('故事方案')
    await expect(panel.locator('.sa-chips')).toContainText('第 01 场')

    await panel.locator('.sa-modes button', { hasText: '修改' }).click()
    await panel.locator('.sa-compose textarea').fill('改成雨夜并收紧节奏')
    await panel.locator('.sa-compose-foot button').click()

    const candidate = panel.locator('.sa-candidate')
    await expect(candidate).toBeVisible()
    await expect(candidate).toContainText('雨夜')
    await candidate.getByRole('button', { name: '采用', exact: true }).click()
    await expect(panel.locator('.sa-scroll')).toContainText('已采用')

    await page.locator('.sfc-tabs button', { hasText: '结构化正文' }).click()
    await expect(page.locator('.sde-goal input').first()).toHaveValue(/雨夜/)
  })

  test('上游改人物身份后给出非阻塞提示，确认后记录影响报告', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '人物体系' }).click()
    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    await page.locator('.ce-field').filter({ hasText: '身份与职业' }).locator('textarea').fill('退伍军人，旧城邮局临时工')
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()
    await expect(page.locator('.impact')).toHaveCount(0)

    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    const banner = page.locator('.impact-banner')
    await expect(banner).toBeVisible()
    await expect(banner).toContainText('顾沉')
    await expect(banner).toContainText('身份')
    await expect(banner).toContainText('可能影响')

    await banner.locator('button', { hasText: '生成影响报告' }).click()
    const modal = page.locator('.impact')
    await expect(modal).toBeVisible()
    await expect(modal.locator('.impact-kpis article')).toHaveCount(4)
    await expect(modal.locator('.impact-groups article')).toHaveCount(3)
    await expect(modal.locator('.impact-groups article', { hasText: '直接冲突' })).toBeVisible()
    await modal.locator('.impact-foot button', { hasText: '查看影响详情' }).click()
    await expect(modal.locator('.impact-groups li small').first()).toBeVisible()
    await modal.locator('.impact-foot button', { hasText: '确认修改' }).click()

    await expect(page.locator('.impact')).toHaveCount(0)
    await expect(banner).toHaveCount(0)
    await expect(page.locator('.toast').last()).toContainText('影响报告已确认')
  })

  test('导入分析经模型适配器取结构化人物与事件，未接模型时标注规则兜底', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sfc-entry-item', { hasText: '从已有内容开始' }).click()
    await page.locator('.sfc-choice-item', { hasText: '导入剧本' }).click()
    const script = [
      '第1集 雾夜来信', '内景 咖啡馆 夜', '林晚：你终于来了。', '周屿：我来拿回那封信。', '林晚：信不是我写的。',
      '第2集 旧地址', '外景 旧公寓 日', '林晚：门牌号对不上。', '周屿：对不上才是线索。', '林晚：你在骗我。',
      '第3集 公开对峙', '内景 邮局 日', '周屿：当众打开它。', '林晚：你会后悔。', '周屿：我已经后悔了。',
    ].join('\n')
    await page.locator('.sfc-file').setInputFiles({ name: '雾城来信-已有剧本.txt', mimeType: 'text/plain', buffer: Buffer.from(script) })
    await page.getByRole('button', { name: '分析内容完整度' }).click()

    const result = page.locator('.sfc-import-result')
    await expect(result.locator('.sfc-source-tag')).toContainText('规则兜底')
    await expect(result.locator('.sfc-source-note')).toContainText('未接入导入模型')
    await expect(result.locator('.sfc-semantic')).toContainText('识别人物')
    await expect(result.locator('.sfc-semantic')).toContainText('关键事件')
    await expect(result.locator('.sfc-semantic')).toContainText('林晚')
    await expect(result.locator('.sfc-semantic')).toContainText('E01')
  })

  test('初始化输入中途离开后重新进入可恢复草稿，也可放弃重新开始', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sfc-entry-item', { hasText: '从创意开始' }).click()
    await page.locator('.sfc-choice-item', { hasText: '我有一个创意' }).click()
    await page.locator('.sfc-entry-textarea').fill('一个总替别人写信的女孩，收到了一封写给自己的旧信。')
    await page.locator('.sfc-entry-actions', { hasText: '生成故事创意方案' }).getByRole('button', { name: '生成故事创意方案' }).click()
    await expect(page.locator('.sfc-entry-result')).toContainText('故事创意方案')

    await page.reload()
    await expect(page.locator('.sfc-draft')).toContainText('未完成的初始化')
    await expect(page.locator('.sfc-entry-result')).toContainText('替别人写信')

    await page.locator('.sfc-draft .sfc-link', { hasText: '放弃草稿重新开始' }).click()
    await expect(page.locator('.sfc-draft')).toHaveCount(0)
    await expect(page.locator('.sfc-entry-result')).toHaveCount(0)
    await expect(page.locator('.sfc-entry-textarea')).toHaveValue('')
  })

  test('导入内容为空时不给分析结果，提示先上传或粘贴正文', async ({ page }) => {
    await page.goto(ENTRY)
    await page.locator('.sfc-entry-item', { hasText: '从已有内容开始' }).click()
    await page.locator('.sfc-choice-item', { hasText: '导入剧本' }).click()

    const analyze = page.getByRole('button', { name: '分析内容完整度' })
    await expect(analyze).toBeDisabled()
    await page.locator('.sfc-entry-textarea').fill('   ')
    await expect(analyze).toBeDisabled()
    await expect(page.locator('.sfc-entry-input .sfc-entry-actions')).toContainText('上传文件或粘贴正文')
    await expect(page.locator('.sfc-import-result')).toHaveCount(0)
  })

  test('分集规划可拖动调整集序，也可只重新生成当前集', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=episode')
    await expect(page.locator('.epb-episode')).toHaveCount(24)

    const movedTitle = (await page.locator('.epb-episode').nth(1).locator('b').textContent())?.trim() ?? ''
    expect(movedTitle.length).toBeGreaterThan(0)
    await page.locator('.epb-episode').nth(1).evaluate((el) => {
      el.dispatchEvent(new DragEvent('dragstart', { bubbles: true, dataTransfer: new DataTransfer() }))
    })
    await page.locator('.epb-episode').nth(0).evaluate((el) => {
      el.dispatchEvent(new DragEvent('drop', { bubbles: true }))
    })

    const change = page.locator('.epb-modal', { hasText: '调整集序' })
    if (await change.count()) {
      await expect(change).toContainText('新顺序')
      await change.locator('.epb-btn', { hasText: '应用候选' }).click()
    }
    await expect(page.locator('.epb-episode').first()).toContainText(movedTitle)
    await expect(page.locator('.epb-episode')).toHaveCount(24)

    await page.locator('.epb-episode').nth(2).click()
    await expect(page.locator('.epb-editor')).toContainText('第 3 集')
    await page.locator('.epb-editor .epb-btn', { hasText: '重新生成本集' }).click()

    const regen = page.locator('.epb-modal', { hasText: '重新生成第 3 集' })
    await expect(regen).toBeVisible()
    await expect(regen).toContainText('本集剧情目标')
    await regen.locator('.epb-btn', { hasText: '确认调整' }).click()
    await expect(page.locator('.epb-modal')).toHaveCount(0)
    await expect(page.locator('.epb-episode')).toHaveCount(24)
  })

  test('定稿页可保存当前版本，并从历史版本恢复', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=deliver')
    await page.locator('.fin-head .fin-btn', { hasText: '保存当前版本' }).click()
    await expect(page.locator('.fin-versions')).toContainText('手动版本')

    await page.locator('.fin-versions > div', { hasText: '手动版本' }).first().locator('.fin-link', { hasText: '恢复' }).click()
    await expect(page.locator('.fin-versions')).toContainText('恢复自 手动版本')
    await expect(page.locator('.fin-versions > div', { hasText: '恢复前快照' }).first()).toBeVisible()
  })

  test('影响报告可暂不处理，改动仍保存在作品数据里', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto(ENTRY)
    await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
    await page.locator('.sfc-story-tabs button', { hasText: '人物体系' }).click()
    await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
    await page.locator('.ce-field').filter({ hasText: '身份与职业' }).locator('textarea').fill('退伍军人，旧城邮局临时工')
    await page.locator('.ce-btn.is-primary', { hasText: '应用修改' }).click()

    await page.locator('.sf-step-btn', { hasText: '分集剧本' }).click()
    await page.locator('.impact-banner button', { hasText: '生成影响报告' }).click()
    const modal = page.locator('.impact')
    await expect(modal).toBeVisible()
    await modal.locator('.impact-foot button', { hasText: '暂不处理' }).click()

    await expect(page.locator('.impact')).toHaveCount(0)
    await expect(page.locator('.impact-banner')).toHaveCount(0)
    await expect(page.locator('.toast').last()).toContainText('已暂不处理影响报告')
  })

  test('分集剧本可调整场次顺序并新增旁白内容块，改动自动保存', async ({ page }) => {
    await seedFinalReady(page)
    await page.goto('/workspace/create?project=SP-26031&ep=17&stage=script&step=script')

    const scenes = page.locator('.sde-scene')
    await expect(scenes).toHaveCount(2)
    const movedLocation = (await scenes.nth(1).locator('.sde-scene-main b').textContent())?.trim() ?? ''
    expect(movedLocation.length).toBeGreaterThan(0)

    await scenes.nth(1).locator('.sde-scene-tools em[title="上移场次"]').click()
    await expect(page.locator('.sde-scene').first().locator('.sde-scene-main b')).toHaveText(movedLocation)
    await expect(page.locator('.sde-scene').first().locator('.sde-scene-no')).toHaveText('01')

    const editor = page.locator('.sde').first()
    const before = await editor.locator('.sde-block').count()
    await editor.locator('.sde-add', { hasText: '旁白' }).click()
    await expect(editor.locator('.sde-block')).toHaveCount(before + 1)
    await expect(editor.locator('.sde-block').last().locator('select[aria-label="内容类型"]')).toHaveValue('narration')
    await expect(editor.locator('.sde-save')).toContainText('已保存')

    await page.reload()
    await expect(page.locator('.sde-scene').first().locator('.sde-scene-main b')).toHaveText(movedLocation)
  })
})



