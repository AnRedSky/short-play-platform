/**
 * 项目工作台「剧本创作」阶段的验收截图。
 *
 * 用法：
 *   1) npm run dev -- --port 5199 --strictPort
 *   2) node scripts/studio-shots.mjs
 *
 * 输出 docs/rebuild/screenshots/31-… 至 43-…，并报告控制台错误。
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
  await page.evaluate(() => document.querySelectorAll('.toast').forEach((el) => el.remove()))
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
await page.locator('.sfc-entry-item', { hasText: '从创意开始' }).click()
await page.locator('.sfc-choice-item', { hasText: '我有一个创意' }).click()
await page.locator('.sfc-entry-textarea').fill('一个总替别人写信的女孩，收到了一封写给自己的旧信。')
await page.locator('.sfc-entry-actions', { hasText: '生成故事创意方案' }).getByRole('button', { name: '生成故事创意方案' }).click()
await page.getByRole('button', { name: '生成三套故事方向' }).click()
await page.locator('.sfc-direction-card').first().waitFor()
await settle(page, 250)
await shot(page, '39-项目工作台-创作入口从创意开始.png')

await page.locator('.sfc-entry-item', { hasText: '从已有内容开始' }).click()
await page.locator('.sfc-choice-item', { hasText: '导入剧本' }).click()
const sample = [
  '第1集 雾夜来信', '内景 咖啡馆 夜', '林晚：你终于来了。', '周屿：我来拿回那封信。', '林晚：信不是我写的。', '周屿：可字迹是你的。',
  '第2集 旧地址', '外景 旧公寓 日', '林晚：门牌号对不上。', '周屿：对不上才是线索。', '林晚：你在骗我。', '周屿：我在试探你。',
  '第3集 公开对峙', '内景 邮局 日', '周屿：当众打开它。', '林晚：你会后悔。', '周屿：我已经后悔了。', '林晚：那就别打开。',
].join('\n')
await page.locator('.sfc-file').setInputFiles({ name: '雾城来信-已有剧本.txt', mimeType: 'text/plain', buffer: Buffer.from(sample) })
await page.getByRole('button', { name: '分析内容完整度' }).click()
await page.locator('.sfc-import-result').waitFor()
await page.getByRole('button', { name: '确认分析结果' }).click()
await page.locator('.sfc-plan-preview').waitFor()
await settle(page, 250)
await shot(page, '40-项目工作台-创作入口从已有内容开始.png')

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
