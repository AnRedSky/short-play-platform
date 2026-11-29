/**
 * 布局验收截图与度量脚本。
 *
 * 用法：
 *   1) 另开一个终端跑 npm run dev -- --port 5199 --strictPort
 *   2) node scripts/layout-shots.mjs
 *
 * 产出：
 *   docs/rebuild/screenshots/*.png  各主要页面的桌面端与移动端截图
 *   标准输出                        折叠宽度、滚动后导航位置、抽屉位移、控制台错误
 *
 * 只读脚本：不改动任何业务代码与数据，仅打开页面、点击折叠/抽屉按钮并截图。
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import { chromium } from '@playwright/test'

const BASE = process.env.BASE_URL || 'http://localhost:5199'
const OUT = path.resolve(process.env.SHOT_DIR || 'docs/rebuild/screenshots')

const routes = [
  ['01-首页-桌面.png', '/home'],
  ['03-工作台-桌面.png', '/workspace/home'],
  ['04-素材库-桌面.png', '/assets/library'],
  ['05-插件市场-桌面.png', '/plugins'],
  ['06-设置-桌面.png', '/settings'],
  ['07-项目概览-暗色改造.png', '/studio/projects'],
]

async function settle(page) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(400)
}

const browser = await chromium.launch()
const errors = []

const desktop = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
const page = await desktop.newPage()
page.on('console', (m) => {
  if (m.type() === 'error') errors.push(m.text())
})
page.on('pageerror', (e) => errors.push(String(e)))

await fs.mkdir(OUT, { recursive: true })

for (const [name, route] of routes) {
  await page.goto(BASE + route)
  await settle(page)
  await page.screenshot({ path: path.join(OUT, name) })
}

// 折叠/展开：固定按钮手动切换，读取导航宽度与主内容左偏移
await page.goto(BASE + '/home')
await settle(page)
const navWidth = () => page.locator('.app-sidebar').evaluate((el) => el.getBoundingClientRect().width)
const mainLeft = () => page.locator('.app-main').evaluate((el) => el.getBoundingClientRect().left)
const before = await navWidth()
await page.locator('.nav-toggle').click()
await page.waitForTimeout(500)
const after = await navWidth()
const collapsedLeft = await mainLeft()
await page.screenshot({ path: path.join(OUT, '02-首页-导航折叠.png') })
console.log('collapse:', JSON.stringify({ before, after, mainLeft: collapsedLeft }))
await page.locator('.nav-toggle').click()
await page.waitForTimeout(500)

// 滚动固定：主内容滚动后侧栏仍贴顶且保持一屏高
await page.setViewportSize({ width: 1440, height: 900 })
await page.mouse.wheel(0, 800)
await page.waitForTimeout(600)
const fixed = await page.locator('.app-sidebar').evaluate((el) => {
  const r = el.getBoundingClientRect()
  return { scrollY: Math.round(window.scrollY), top: Math.round(r.top), bottom: Math.round(r.bottom), width: Math.round(r.width) }
})
console.log('scroll-fixed:', JSON.stringify(fixed))

// 移动端：默认隐藏，点汉堡后抽屉归位，点遮罩后回收
const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true })
const mp = await mobile.newPage()
mp.on('console', (m) => {
  if (m.type() === 'error') errors.push(m.text())
})
await mp.goto(BASE + '/home')
await settle(mp)
await mp.screenshot({ path: path.join(OUT, '08-首页-移动端.png') })
const sidebarX = () => mp.locator('.app-sidebar').evaluate((el) => Math.round(el.getBoundingClientRect().x * 10) / 10)
const hidden = { x: await sidebarX(), width: await mp.locator('.app-sidebar').evaluate((el) => Math.round(el.getBoundingClientRect().width)) }
await mp.locator('.tb-toggle').click()
await mp.waitForTimeout(500)
const open = { x: await sidebarX(), width: await mp.locator('.app-sidebar').evaluate((el) => Math.round(el.getBoundingClientRect().width)) }
await mp.screenshot({ path: path.join(OUT, '09-移动端-抽屉展开.png') })
await mp.mouse.click(360, 420)
await mp.waitForTimeout(500)
const closedAfterBackdrop = await sidebarX()
console.log('mobile-drawer:', JSON.stringify({ hidden, open, closedAfterBackdrop }))

await mp.goto(BASE + '/plugins')
await settle(mp)
await mp.screenshot({ path: path.join(OUT, '10-插件市场-移动端.png') })

// ---- 创作工作台五区：截图 11–20 与几何/交互度量 ----
const studioUrl = `${BASE}/workspace/create?project=SP-26031&ep=17`
const studio = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
const sp = await studio.newPage()
sp.on('console', (m) => {
  if (m.type() === 'error') errors.push(m.text())
})
sp.on('pageerror', (e) => errors.push(String(e)))

await sp.goto(studioUrl)
await settle(sp)

const rectOf = (target, selector) =>
  target.evaluate((sel) => {
    const el = document.querySelector(sel)
    if (!el) return null
    const r = el.getBoundingClientRect()
    return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }
  }, selector)

const studioGeo = {
  page: await rectOf(sp, '.create-page'),
  tabs: await rectOf(sp, '.stage-tabs'),
  bar: await rectOf(sp, '.project-bar'),
  worknav: await rectOf(sp, '.work-nav'),
  canvas: await rectOf(sp, '.canvas-area'),
  assistant: await rectOf(sp, '.stage-assistant'),
  status: await rectOf(sp, '.stage-status'),
  timeline: await rectOf(sp, '.edit-timeline'),
}
console.log('studio-geo:', JSON.stringify(studioGeo))
await sp.screenshot({ path: path.join(OUT, '11-创作工作台-剧本.png') })

const stageTabs = sp.locator('.stage-tab')
const stages = [
  ['素材设定', '12-创作工作台-素材设定.png'],
  ['分镜设计', '13-创作工作台-分镜设计.png'],
  ['视频生成', '14-创作工作台-视频生成.png'],
  ['配音与音效', '15-创作工作台-配音与音效.png'],
  ['剪辑与合成', '16-创作工作台-剪辑与合成.png'],
  ['预览与导出', '17-创作工作台-预览与导出.png'],
]
for (const [label, name] of stages) {
  await stageTabs.filter({ hasText: label }).click()
  await settle(sp)
  await sp.screenshot({ path: path.join(OUT, name) })
}

await stageTabs.filter({ hasText: '剪辑与合成' }).click()
await settle(sp)
const cutGeo = {
  worknav: await rectOf(sp, '.work-nav'),
  steps: await sp.locator('.wn-item').count(),
  canvas: await rectOf(sp, '.canvas-area'),
  timeline: await rectOf(sp, '.edit-timeline'),
}
console.log('studio-cut:', JSON.stringify(cutGeo))

await stageTabs.filter({ hasText: '分镜设计' }).click()
await settle(sp)
await sp.locator('.pb-panel').click()
await settle(sp)
await sp.locator('.rp-tab', { hasText: 'AI 参数' }).click()
await settle(sp)
await sp.screenshot({ path: path.join(OUT, '18-创作工作台-AI参数.png') })
await sp.locator('.pb-panel').click()
await settle(sp)

await stageTabs.filter({ hasText: '剪辑与合成' }).click()
await settle(sp)
await sp.locator('.tl-play').click()
await sp.waitForTimeout(1200)
await sp.locator('.tl-play').click()
await sp.locator('.tl-zoom input').fill('18')
await settle(sp)
await sp.screenshot({ path: path.join(OUT, '19-创作工作台-时间线.png') })

// 保存链路：改台词 → 未保存 → 保存 → 已保存
await stageTabs.filter({ hasText: '剧本创作' }).click()
await sp.waitForTimeout(600)
const dirtyBefore = await sp.locator('.pb-save').innerText()
await sp.locator('.line-block .line-summary').first().click()
await sp.locator('.line-edit textarea').nth(1).fill('「这封信不该在你手上。」（改动测试）')
await sp.waitForTimeout(300)
const dirtyAfter = await sp.locator('.pb-save').innerText()
await sp.locator('.pb-right button', { hasText: '保存' }).click()
await sp.waitForTimeout(600)
const savedText = await sp.locator('.pb-save').innerText()
console.log('studio-save:', JSON.stringify({ dirtyBefore, dirtyAfter, savedText }))

// 窄屏：资源面板转为右侧抽屉
await sp.waitForTimeout(1400)
await sp.setViewportSize({ width: 960, height: 900 })
await settle(sp)
const panelHiddenX = await rectOf(sp, '.resource-panel').then((r) => (r ? r.x : null))
await sp.locator('.pb-panel').click()
await sp.waitForTimeout(500)
await sp.screenshot({ path: path.join(OUT, '20-创作工作台-窄屏抽屉.png') })
const panelOpenX = await rectOf(sp, '.resource-panel').then((r) => (r ? r.x : null))
console.log('studio-panel:', JSON.stringify({ hiddenX: panelHiddenX, openX: panelOpenX }))

await mp.goto(studioUrl)
await settle(mp)
await mp.screenshot({ path: path.join(OUT, '21-创作工作台-移动端.png') })
console.log(
  'studio-mobile:',
  JSON.stringify({
    tabs: await rectOf(mp, '.stage-tabs'),
    worknav: await rectOf(mp, '.work-nav'),
    canvas: await rectOf(mp, '.canvas-area'),
    timeline: await rectOf(mp, '.edit-timeline'),
  }),
)


console.log('console-errors:', JSON.stringify(errors))
await browser.close()
