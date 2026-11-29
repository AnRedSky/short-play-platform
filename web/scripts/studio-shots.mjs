/**
 * 剧本创作工作台的验收截图。
 *
 * 用法：
 *   1) npm run dev -- --port 5199 --strictPort
 *   2) node scripts/studio-shots.mjs
 *
 * 输出 docs/rebuild/screenshots/31-… 至 40-…，并在标准输出报告控制台错误与关键交互结果。
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import { chromium } from '@playwright/test'

const BASE = process.env.BASE_URL || 'http://localhost:5199'
const OUT = path.resolve(process.env.SHOT_DIR || 'docs/rebuild/screenshots')
const ROUTE = '/creation/studio'

async function settle(page, ms = 450) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(ms)
}

async function shot(page, name) {
  await page.screenshot({ path: path.join(OUT, name) })
  console.log('shot:', name)
}

async function gotoNav(page, label) {
  await page.locator('.ss-flow-main', { hasText: label }).click()
  await page.waitForTimeout(350)
}

async function gotoManage(page, label = '创作记录') {
  await page.locator('.ss-manage-row', { hasText: label }).click()
  await page.waitForTimeout(350)
}

const browser = await chromium.launch()
const errors = []
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
await context.addInitScript(() => {
  if (!sessionStorage.getItem('studio-shot-init')) {
    localStorage.removeItem('sp_script_studio_v1')
    sessionStorage.setItem('studio-shot-init', '1')
  }
})
const page = await context.newPage()
page.on('console', (m) => {
  if (m.type() === 'error') errors.push(m.text())
})
page.on('pageerror', (e) => errors.push(String(e)))

await fs.mkdir(OUT, { recursive: true })
await page.goto(BASE + ROUTE)
await page.waitForSelector('.ss-page')
await settle(page, 700)

await shot(page, '31-剧本创作-创作任务.png')

await gotoNav(page, '分集剧本')
await shot(page, '32-剧本创作-分集剧本编辑器.png')

await gotoNav(page, '人物设计')
await shot(page, '33-剧本创作-人物设计.png')

await gotoNav(page, '剧情设计')
await shot(page, '34-剧本创作-剧情设计.png')

await gotoNav(page, '剧情状态')
await shot(page, '35-剧本创作-剧情状态.png')

await gotoNav(page, '分集规划')
await shot(page, '36-剧本创作-分集规划.png')

await gotoNav(page, '剧本审核')
await shot(page, '37-剧本创作-审核.png')

await gotoNav(page, '剧本定稿')
await shot(page, '38-剧本创作-定稿交付.png')

await gotoManage(page)
await shot(page, '39-剧本创作-创作管理.png')

// 智能助手：生成一条候选并采纳第一条
await page.locator('.ss-ai textarea').fill('把第 3 集结尾改成录音笔自动播放')
await page.locator('.ss-ai-send').click()
await page.waitForTimeout(500)
const firstAccept = page.locator('.ss-cand .ss-mini-btn', { hasText: '采纳' }).first()
if (await firstAccept.count()) {
  await firstAccept.click()
  await page.waitForTimeout(350)
}
await gotoNav(page, '创作任务')
await shot(page, '40-剧本创作-智能助手候选.png')

// 等提示消散后再拍入口抽屉
await page.waitForTimeout(2600)

// 入口抽屉与三步启动分析
await page.locator('.ss-entry').click()
await page.waitForTimeout(350)
await shot(page, '41-剧本创作-六种入口.png')
// 入口抽屉底部：三步启动分析与已具备成果
await page.locator('.drawer').evaluate((el) => {
  el.scrollTop = el.scrollHeight
})
await page.waitForTimeout(300)
await shot(page, '47-剧本创作-三步启动分析.png')
await page.keyboard.press('Escape')
await page.waitForTimeout(300)

// 版本抽屉
await page.locator('.ss-top-actions button', { hasText: '版本' }).click()
await page.waitForTimeout(350)
await shot(page, '42-剧本创作-版本管理.png')
await page.keyboard.press('Escape')
await page.waitForTimeout(250)

// 审核抽屉：对第 3 集跑一次检查
await page.locator('.ss-top-actions button', { hasText: '审核' }).click()
await page.waitForTimeout(350)
await page.locator('.ss-review-run button', { hasText: '开始检查' }).click()
await page.waitForTimeout(450)
await shot(page, '43-剧本创作-审核抽屉.png')
await page.keyboard.press('Escape')
await page.waitForTimeout(2700)

// 定稿抽屉
await page.locator('.ss-top-actions button', { hasText: '定稿' }).click()
await page.waitForTimeout(350)
await shot(page, '44-剧本创作-定稿门禁.png')
await page.keyboard.press('Escape')
await page.waitForTimeout(250)

// 1360 宽：助手自动变为覆盖式抽屉
await page.setViewportSize({ width: 1360, height: 860 })
await page.waitForTimeout(500)
await page.screenshot({ path: path.join(OUT, '45-剧本创作-1360助手覆盖.png') })
console.log('shot: 45-剧本创作-1360助手覆盖.png')

// 900 宽：导航变横向、内容单列（先收起助手，看主内容）
await page.locator('.ss-ai-close').click()
await page.setViewportSize({ width: 900, height: 900 })
await page.waitForTimeout(500)
await page.screenshot({ path: path.join(OUT, '46-剧本创作-900窄屏.png'), fullPage: false })
console.log('shot: 46-剧本创作-900窄屏.png')

const metrics = await page.evaluate(() => {
  const box = (selector) => {
    const el = document.querySelector(selector)
    if (!el) return null
    const r = el.getBoundingClientRect()
    return { w: Math.round(r.width), h: Math.round(r.height), x: Math.round(r.x) }
  }
  return {
    nav: box('.ss-nav'),
    main: box('.ss-main'),
    ai: box('.ss-ai'),
    contentScroll: document.querySelector('.ss-content')?.scrollHeight,
    docWidth: document.documentElement.scrollWidth,
  }
})
console.log('metrics:', JSON.stringify(metrics))
console.log('console-errors:', JSON.stringify(errors))

await browser.close()
if (errors.length) process.exitCode = 1
