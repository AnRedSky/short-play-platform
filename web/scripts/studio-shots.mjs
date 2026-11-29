/**
 * 项目工作台「剧本创作」阶段的验收截图。
 *
 * 用法：
 *   1) npm run dev -- --port 5199 --strictPort
 *   2) node scripts/studio-shots.mjs
 *
 * 输出 docs/rebuild/screenshots/31-… 至 38-…，并报告控制台错误。
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import { chromium } from '@playwright/test'

const BASE = process.env.BASE_URL || 'http://localhost:5199'
const OUT = path.resolve(process.env.SHOT_DIR || 'docs/rebuild/screenshots')
const ENTRY = '/workspace/create?project=SP-26031&ep=17&stage=script&step=task'

async function settle(page, ms = 450) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(ms)
}

async function shot(page, name) {
  await page.screenshot({ path: path.join(OUT, name) })
  console.log('shot:', name)
}

async function gotoStep(page, label) {
  const group = page.locator('.sf-step-btn', { hasText: label })
  if (await group.count()) {
    await group.first().click()
    await page.waitForTimeout(350)
    return
  }
  await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
  await page.locator('.sfc-story-tabs button', { hasText: label }).click()
  await page.waitForTimeout(350)
}

const browser = await chromium.launch()
const errors = []
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
const page = await context.newPage()
page.on('console', (m) => {
  if (m.type() === 'error') errors.push(m.text())
})
page.on('pageerror', (e) => errors.push(String(e)))

await fs.mkdir(OUT, { recursive: true })
await page.goto(BASE + '/home')
await page.evaluate(() => localStorage.setItem('sp_studio_identity', 'i-owner'))
await page.goto(BASE + ENTRY)
await settle(page, 600)

await shot(page, '31-项目工作台-剧本创作任务.png')

await gotoStep(page, '分集剧本')
await shot(page, '32-项目工作台-剧本分集剧本.png')

await gotoStep(page, '人物设计')
await shot(page, '33-项目工作台-剧本人物设计.png')

await gotoStep(page, '剧情状态')
await shot(page, '34-项目工作台-剧本剧情状态.png')

await gotoStep(page, '分集规划')
await shot(page, '35-项目工作台-剧本分集规划.png')

await gotoStep(page, '剧本审核')
await shot(page, '36-项目工作台-剧本审核.png')

await gotoStep(page, '剧本定稿')
await shot(page, '37-项目工作台-剧本定稿.png')

await page.goto(BASE + ENTRY)
await settle(page, 600)
await page.locator('.sfc-entry-item', { hasText: '从创作模板开始' }).click()
await page.waitForTimeout(300)
await page.locator('.sfc-template-chip', { hasText: '悬疑反转' }).click()
await page.waitForTimeout(2600)
await shot(page, '39-项目工作台-创作方式模板.png')

await page.locator('.sfc-entry-item', { hasText: '从已有剧本开始' }).click()
await page.waitForTimeout(2600)
await shot(page, '40-项目工作台-创作方式已有剧本.png')

await page.locator('.sf-step-btn', { hasText: '故事创作' }).click()
await page.locator('.sfc-story-tabs button', { hasText: '故事构思' }).click()
await page.locator('.sfc-action', { hasText: '手动编辑' }).click()
await page.waitForTimeout(400)
await shot(page, '41-项目工作台-剧本手动编辑.png')
await page.locator('.ce-close').click()

await page.locator('.sfc-action', { hasText: '智能生成' }).click()
await page.waitForTimeout(500)
await shot(page, '42-项目工作台-剧本智能生成草稿.png')
await page.locator('.ce-close').click()

await page.setViewportSize({ width: 1440, height: 900 })
await page.goto(BASE + '/workspace/create?project=SP-26028&ep=1&stage=script&step=task')
await settle(page, 600)
await shot(page, '43-项目工作台-剧本创作引导.png')

await page.setViewportSize({ width: 960, height: 900 })
await page.goto(BASE + ENTRY.replace('step=task', 'step=script'))
await settle(page, 600)
await shot(page, '38-项目工作台-剧本窄屏.png')

console.log('console errors:', errors.length, errors)
await browser.close()
