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

const options = await page.locator('#sg-model-select option').allInnerTexts()
console.log('模型选项:', options.join(' | '))
await page.locator('#sg-model-select').selectOption({ index: options.length > 1 ? 1 : 0 })
await page.locator('#sg-scene-select').selectOption({ index: 1 }).catch(() => {})
await page.waitForTimeout(300)
await shot('91-模型生成面板-切换模型与场次.png')

const buttons = page.locator('.sg-buttons button')
console.log('功能按钮数:', await buttons.count())
await buttons.first().click()
await page.locator('.sg-running').waitFor({ timeout: 10000 })
await page.waitForTimeout(1200)
await shot('92-模型生成面板-生成中.png')

await page.locator('.sg-error').waitFor({ timeout: 120000 })
await page.waitForTimeout(300)
await shot('93-模型生成面板-失败可解释.png')
console.log('失败提示:', (await page.locator('.sg-error').innerText()).replace(/\n/g, ' / '))

console.log('console errors:', errors.length ? errors.join(' | ') : '无')
await browser.close()
