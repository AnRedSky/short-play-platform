/**
 * 工作区右栏「模型生成」面板验收截图。
 *
 * 用法（后端 8100、前端 5173 都已启动）：
 *   node scripts/assist-panel-shots.mjs
 *
 * 输出到 docs/audit-shots-2026-12-05/90-…，并报告控制台错误。
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import { chromium } from '@playwright/test'

const BASE = process.env.BASE_URL || 'http://localhost:5173'
const API = process.env.API_BASE || 'http://localhost:8100/api/v1'
const PROJECT = process.env.PROJECT_ID || '402ae702-8080-4277-8f6a-39434e7d77ad'
const OUT = path.resolve('..', 'docs', 'audit-shots-2026-12-05')
const ENTRY = `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=task`

const login = await fetch(`${API}/auth/login`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email: 'admin@localhost', password: 'ChangeMeNow-2026!' }),
}).then((response) => response.json())
const tokens = login.data

await fs.mkdir(OUT, { recursive: true })

const browser = await chromium.launch()
const errors = []
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
const page = await context.newPage()
page.on('console', (message) => {
  if (message.type() === 'error') errors.push(message.text())
})
page.on('pageerror', (error) => errors.push(String(error)))

await page.goto(BASE + '/home')
await page.evaluate(([access, refresh]) => {
  localStorage.setItem('sp_studio_access', access)
  localStorage.setItem('sp_studio_refresh', refresh)
  localStorage.setItem('sp-create-assistant-open', '1')
}, [tokens.access_token, tokens.refresh_token])
await page.goto(BASE + ENTRY)
await page.waitForLoadState('networkidle')
await page.waitForTimeout(800)

async function shot(name) {
  await page.screenshot({ path: path.join(OUT, name) })
  console.log('shot:', name)
}

await page.locator('.stage-generate').waitFor({ timeout: 20000 })
await page.waitForTimeout(600)
await shot('90-模型生成面板-默认模型.png')

// 模型管理里同样「启用」的图像、语音模型为什么不在下拉里：点开看它自己怎么解释。
const excludedToggle = page.locator('.sg-excluded-toggle')
if (await excludedToggle.count()) {
  console.log('不出现的模型:', (await excludedToggle.innerText()).replace(/\s+/g, ' '))
  await excludedToggle.click()
  await page.waitForTimeout(300)
  await shot('101-模型生成面板-未列出模型的原因.png')
  await excludedToggle.click()
  await page.waitForTimeout(200)
}

const options = await page.locator('#sg-model-select option').allInnerTexts()
console.log('模型选项:', options.join(' | '))
await page.locator('#sg-model-select').selectOption({ index: options.length > 1 ? 1 : 0 })
await page.locator('#sg-scene-select').selectOption({ index: 1 }).catch(() => {})
await page.waitForTimeout(300)
await shot('91-模型生成面板-切换模型与场次.png')

// 截图要的是「能换模型」，生成要走当前主模型：备用档在本机冷启动很慢，别拿它当生成样本。
const primaryIndex = options.findIndex((text) => text.includes('（主模型）'))
if (primaryIndex >= 0) await page.locator('#sg-model-select').selectOption({ index: primaryIndex })
await page.waitForTimeout(200)

const buttons = page.locator('.sg-buttons button')
console.log('功能按钮数:', await buttons.count())
await buttons.first().click()
await page.locator('.sg-running').waitFor({ timeout: 10000 })
await page.waitForTimeout(1200)
await shot('92-模型生成面板-生成中.png')

// 真实模型可用时走成功分支；上游不可用时回落到失败分支，两条都要留证据。
const outcome = await Promise.race([
  page.locator('.sg-result').waitFor({ timeout: 180000 }).then(() => 'result'),
  page.locator('.sg-error').waitFor({ timeout: 180000 }).then(() => 'error'),
]).catch(() => 'timeout')

if (outcome === 'result') {
  await page.waitForTimeout(300)
  await shot('93-模型生成面板-生成成功.png')
  console.log('生成结果:', (await page.locator('.sg-result').innerText()).replace(/\n/g, ' / ').slice(0, 400))

  await page.locator('.sg-result-actions button', { hasText: '保留为候选' }).click()
  await page.waitForTimeout(2600)
  const candidate = page.locator('.sg-candidate-head').first()
  if (await candidate.count()) {
    await candidate.click()
    await page.waitForTimeout(600)
    await shot('94-模型生成面板-候选结果库.png')
    console.log('候选条数:', await page.locator('.sg-candidates li').count())
  }
} else if (outcome === 'error') {
  await page.waitForTimeout(300)
  await shot('93-模型生成面板-失败可解释.png')
  console.log('失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n/g, ' / '))
} else {
  await shot('93-模型生成面板-等待超时.png')
  console.log('生成本次没有在 180 秒内给出结果')
}

// 停止等待：提交后立刻取消，界面应给出「已停止等待」，而不是假装还在跑。
await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=script`)
await page.waitForLoadState('networkidle')
await page.waitForTimeout(900)
await page.locator('#sg-scene-select').selectOption({ index: 1 }).catch(() => {})
await page.waitForTimeout(200)
await page.locator('.sg-buttons button').first().click()
await page.locator('.sg-running').waitFor({ timeout: 10000 })
await page.waitForTimeout(400)
await page.locator('.sg-running button', { hasText: '不再等待' }).click()
await page.locator('.sg-error').waitFor({ timeout: 15000 })
await page.waitForTimeout(300)
await shot('100-模型生成面板-停止等待.png')
console.log('停止等待提示:', (await page.locator('.sg-error').innerText()).replace(/\n+/g, ' / '))

// 故事创作：剧本阶段内的故事分区，按钮目录应只出现故事方案、人物小传与拆分主线三颗。
await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=idea`)
await page.waitForLoadState('networkidle')
await page.waitForTimeout(900)
await page.locator('.stage-generate').waitFor({ timeout: 20000 })
const storyButtons = await page.locator('.sg-buttons button').allInnerTexts()
console.log('故事阶段按钮:', storyButtons.map((text) => text.split('\n')[0]).join(' | '))
await shot('95-模型生成面板-故事阶段.png')

await page.locator('.sg-buttons button').first().click()
await page.locator('.sg-running').waitFor({ timeout: 10000 })
const storyOutcome = await Promise.race([
  page.locator('.sg-result').waitFor({ timeout: 180000 }).then(() => 'result'),
  page.locator('.sg-error').waitFor({ timeout: 180000 }).then(() => 'error'),
]).catch(() => 'timeout')

if (storyOutcome === 'result') {
  await page.waitForTimeout(300)
  await shot('96-模型生成面板-故事方案结果.png')
  console.log('故事结果:', (await page.locator('.sg-result').innerText()).replace(/\n/g, ' / ').slice(0, 300))
  const applyButton = page.locator('.sg-result-actions button.is-primary')
  if (await applyButton.count()) {
    await applyButton.first().click()
    await page.waitForTimeout(1400)
    // 故事字段落在「02 故事主线」，切过去看实际写入结果。
    await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=story`)
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(1000)
    const stored = await page.evaluate(() => {
      const all = JSON.parse(localStorage.getItem('sp_script_workspace_v2') || '{}')
      const first = Object.values(all).find((row) => row?.content?.story?.oneLine)
      return {
        oneLine: first?.content?.story?.oneLine || '',
        synopsisLength: (first?.content?.story?.synopsis || '').length,
        theme: first?.content?.story?.theme || '',
      }
    })
    console.log('落盘故事字段:', JSON.stringify(stored))
    await shot('97-模型生成面板-故事方案已采用.png')
  }
} else if (storyOutcome === 'error') {
  await page.waitForTimeout(300)
  await shot('96-模型生成面板-故事方案失败.png')
  console.log('故事失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n/g, ' / '))
}

// 拆分故事主线：拿已采用的故事方案拆出背景、主线、核心冲突与结局方向，采用后写入故事主线四项。
const breakdown = page.locator('.sg-buttons button').filter({ hasText: '拆分故事主线' })
if (await breakdown.count()) {
  await breakdown.first().click()
  await page.locator('.sg-running').waitFor({ timeout: 10000 })
  const breakdownOutcome = await Promise.race([
    page.locator('.sg-result').waitFor({ timeout: 180000 }).then(() => 'result'),
    page.locator('.sg-error').waitFor({ timeout: 180000 }).then(() => 'error'),
  ]).catch(() => 'timeout')

  if (breakdownOutcome === 'result') {
    await page.waitForTimeout(300)
    await shot('102-模型生成面板-拆分主线结果.png')
    const text = await page.locator('.sg-result').innerText()
    console.log('拆分结果:', text.replace(/\n/g, ' / ').slice(0, 400))
    const applyLine = page.locator('.sg-result-actions button.is-primary')
    if (await applyLine.count()) {
      await applyLine.first().click()
      await page.waitForTimeout(1600)
      await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=story`)
      await page.waitForLoadState('networkidle')
      await page.waitForTimeout(1000)
      const storedLine = await page.evaluate(() => {
        const all = JSON.parse(localStorage.getItem('sp_script_workspace_v2') || '{}')
        const first = Object.values(all).find((row) => row?.content?.story?.oneLine)
        const story = first?.content?.story || {}
        return {
          background: (story.background || '').length,
          mainline: (story.mainline || '').length,
          conflict: (story.conflict || '').length,
          ending: (story.ending || '').length,
        }
      })
      console.log('落盘主线字段长度:', JSON.stringify(storedLine))
      await shot('103-模型生成面板-拆分主线已写入.png')
      // 向下滚到「主线与结局」卡，确认四项确实渲染在页面上。
      const endingCard = page.locator('.sfc-card-head', { hasText: '主线与结局' }).first()
      if (await endingCard.count()) {
        await endingCard.scrollIntoViewIfNeeded()
        await page.waitForTimeout(500)
      }
      await shot('104-故事主线页-写入后的背景与主线.png')
    }
  } else if (breakdownOutcome === 'error') {
    await page.waitForTimeout(300)
    await shot('102-模型生成面板-拆分主线失败.png')
    console.log('拆分失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n+/g, ' / '))
  } else {
    console.log('拆分主线等待超时，未拿到结果')
  }
} else {
  console.log('拆分故事主线按钮未出现')
}

// 生成关键事件：顺着刚写入的主线四项排出事件链，采用后写入故事关键事件。
const eventBtn = page.locator('.sg-buttons button').filter({ hasText: '生成关键事件' })
if (await eventBtn.count()) {
  await eventBtn.first().click()
  await page.locator('.sg-running').waitFor({ timeout: 10000 })
  const eventOutcome = await Promise.race([
    page.locator('.sg-result').waitFor({ timeout: 180000 }).then(() => 'result'),
    page.locator('.sg-error').waitFor({ timeout: 180000 }).then(() => 'error'),
  ]).catch(() => 'timeout')

  if (eventOutcome === 'result') {
    await page.waitForTimeout(300)
    await page.locator('.sg-result').scrollIntoViewIfNeeded()
    await page.waitForTimeout(300)
    await shot('105-模型生成面板-关键事件结果.png')
    const text = await page.locator('.sg-result').innerText()
    console.log('事件结果:', text.replace(/\n/g, ' / ').slice(0, 400))
    const applyEvents = page.locator('.sg-result-actions button.is-primary')
    if (await applyEvents.count()) {
      await applyEvents.first().click()
      await page.waitForTimeout(1600)
      await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=plot`)
      await page.waitForLoadState('networkidle')
      await page.waitForTimeout(1000)
      const storedEvents = await page.evaluate(() => {
        const all = JSON.parse(localStorage.getItem('sp_script_workspace_v2') || '{}')
        const first = Object.values(all).find((row) => row?.content?.story?.oneLine)
        return String(first?.content?.story?.events || '')
          .split('\n')
          .filter(Boolean).length
      })
      console.log('落盘关键事件条数:', storedEvents)
      const eventCard = page.locator('.sfc-card-head', { hasText: '关键事件' }).first()
      if (await eventCard.count()) {
        await eventCard.scrollIntoViewIfNeeded()
        await page.waitForTimeout(500)
      }
      await shot('106-关键事件页-写入后的事件链.png')
    }
  } else if (eventOutcome === 'error') {
    await page.waitForTimeout(300)
    await shot('105-模型生成面板-关键事件失败.png')
    console.log('事件失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n+/g, ' / '))
  } else {
    console.log('生成关键事件等待超时，未拿到结果')
  }
} else {
  console.log('生成关键事件按钮未出现')
}

// 生成人物关系：用已有角色与主线排出对立与联盟，采用后整体写入关系表。
const relationBtn = page.locator('.sg-buttons button').filter({ hasText: '生成人物关系' })
if (await relationBtn.count()) {
  await relationBtn.first().click()
  await page.locator('.sg-running').waitFor({ timeout: 10000 })
  const relationOutcome = await Promise.race([
    page.locator('.sg-result').waitFor({ timeout: 180000 }).then(() => 'result'),
    page.locator('.sg-error').waitFor({ timeout: 180000 }).then(() => 'error'),
  ]).catch(() => 'timeout')

  if (relationOutcome === 'result') {
    await page.waitForTimeout(300)
    await page.locator('.sg-result').scrollIntoViewIfNeeded()
    await page.waitForTimeout(300)
    await shot('107-模型生成面板-人物关系结果.png')
    const text = await page.locator('.sg-result').innerText()
    console.log('关系结果:', text.replace(/\n/g, ' / ').slice(0, 400))
    const applyRelations = page.locator('.sg-result-actions button.is-primary')
    if (await applyRelations.count()) {
      await applyRelations.first().click()
      await page.waitForTimeout(1600)
      await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=relations`)
      await page.waitForLoadState('networkidle')
      await page.waitForTimeout(1000)
      const storedRelations = await page.evaluate(() => {
        const all = JSON.parse(localStorage.getItem('sp_script_workspace_v2') || '{}')
        const first = Object.values(all).find((row) => row?.content?.story?.oneLine)
        const rows = JSON.parse(first?.content?.['story.relationships']?.items || '[]')
        return Array.isArray(rows) ? rows.length : 0
      })
      console.log('落盘关系条数:', storedRelations)
      await shot('108-人物关系页-写入后的关系表.png')
    }
  } else if (relationOutcome === 'error') {
    await page.waitForTimeout(300)
    await shot('107-模型生成面板-人物关系失败.png')
    console.log('关系失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n+/g, ' / '))
  } else {
    console.log('生成人物关系等待超时，未拿到结果')
  }
} else {
  console.log('生成人物关系按钮未出现')
}

// 生成创作规划：按已有事件量给集数、单集时长与节奏，采用后写入创作规划。
const planBtn = page.locator('.sg-buttons button').filter({ hasText: '生成创作规划' })
if (await planBtn.count()) {
  await planBtn.first().click()
  await page.locator('.sg-running').waitFor({ timeout: 10000 })
  const planOutcome = await Promise.race([
    page.locator('.sg-result').waitFor({ timeout: 180000 }).then(() => 'result'),
    page.locator('.sg-error').waitFor({ timeout: 180000 }).then(() => 'error'),
  ]).catch(() => 'timeout')

  if (planOutcome === 'result') {
    await page.waitForTimeout(300)
    await page.locator('.sg-result').scrollIntoViewIfNeeded()
    await page.waitForTimeout(300)
    await shot('109-模型生成面板-创作规划结果.png')
    const text = await page.locator('.sg-result').innerText()
    console.log('规划结果:', text.replace(/\n/g, ' / ').slice(0, 400))
    const applyPlan = page.locator('.sg-result-actions button.is-primary')
    if (await applyPlan.count()) {
      await applyPlan.first().click()
      await page.waitForTimeout(1600)
      await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=state`)
      await page.waitForLoadState('networkidle')
      await page.waitForTimeout(1000)
      const storedPlan = await page.evaluate(() => {
        const all = JSON.parse(localStorage.getItem('sp_script_workspace_v2') || '{}')
        const first = Object.values(all).find((row) => row?.content?.story?.oneLine)
        const story = first?.content?.story || {}
        return {
          episodes: story.targetEpisodes || '',
          duration: story.targetDuration || '',
          pace: (story.pace || '').length,
        }
      })
      console.log('落盘规划:', JSON.stringify(storedPlan))
      await shot('110-创作规划页-写入后的规模与节奏.png')
    }
  } else if (planOutcome === 'error') {
    await page.waitForTimeout(300)
    await shot('109-模型生成面板-创作规划失败.png')
    console.log('规划失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n+/g, ' / '))
  } else {
    console.log('生成创作规划等待超时，未拿到结果')
  }
} else {
  console.log('生成创作规划按钮未出现')
}

// 生成分集大纲：分集规划页只出面集大纲按钮，一次排当前集起的若干集，采用后落到分集规划板。
await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=episode`)
await page.waitForLoadState('networkidle')
await page.waitForTimeout(1200)
const episodeButtons = await page.locator('.sg-buttons button').allInnerTexts()
console.log('分集规划按钮:', episodeButtons.map((row) => row.split('\n')[0]).join(' / '))
const scopeNote = page.locator('.sg-scope')
if (await scopeNote.count()) console.log('本次范围:', (await scopeNote.first().innerText()).replace(/\n/g, ' '))
await shot('111-模型生成面板-分集规划.png')

const plansBtn = page.locator('.sg-buttons button').filter({ hasText: '生成分集大纲' })
if (await plansBtn.count()) {
  await plansBtn.first().click()
  await page.locator('.sg-running').waitFor({ timeout: 10000 })
  const plansOutcome = await Promise.race([
    page.locator('.sg-result').waitFor({ timeout: 180000 }).then(() => 'result'),
    page.locator('.sg-error').waitFor({ timeout: 180000 }).then(() => 'error'),
  ]).catch(() => 'timeout')

  if (plansOutcome === 'result') {
    await page.waitForTimeout(300)
    await page.locator('.sg-result').scrollIntoViewIfNeeded()
    await page.waitForTimeout(300)
    await shot('112-模型生成面板-分集大纲结果.png')
    const text = await page.locator('.sg-result').innerText()
    console.log('分集大纲结果:', text.replace(/\n/g, ' / ').slice(0, 500))
    const applyPlans = page.locator('.sg-result-actions button.is-primary')
    if (await applyPlans.count()) {
      await applyPlans.first().click()
      await page.waitForTimeout(1600)
      await page.goto(BASE + `/workspace/create?project=${PROJECT}&ep=1&stage=script&step=episode`)
      await page.waitForLoadState('networkidle')
      await page.waitForTimeout(1200)
      const storedPlans = await page.evaluate(() => {
        const all = JSON.parse(localStorage.getItem('sp_script_workspace_v2') || '{}')
        const first = Object.values(all).find((row) => row?.content?.story?.oneLine)
        const rows = JSON.parse(first?.content?.['episode.board']?.items || '[]')
        return {
          items: Array.isArray(rows) ? rows.length : 0,
          first: rows?.[0]?.title || '',
          target: first?.content?.['episode.board']?.targetCount || '',
        }
      })
      console.log('落盘分集规划:', JSON.stringify(storedPlans))
      await shot('113-分集规划页-写入后的集纲.png')
    }
  } else if (plansOutcome === 'error') {
    await page.waitForTimeout(300)
    await shot('112-模型生成面板-分集大纲失败.png')
    console.log('分集大纲失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n+/g, ' / '))
  } else {
    console.log('生成分集大纲等待超时，未拿到结果')
  }
} else {
  console.log('生成分集大纲按钮未出现')
}

console.log('console errors:', errors.length ? errors.join(' | ') : '无')
await browser.close()
