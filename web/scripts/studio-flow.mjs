/**
 * 剧本创作工作台的定稿链路冒烟检查。
 *
 * 用法：先 npm run dev -- --port 5199 --strictPort，再 node scripts/studio-flow.mjs
 * 覆盖：清高危冲突 → 单集补审 → 全剧审核 → 定稿锁定 → 交接 → 刷新后状态保持。
 */
import { chromium } from '@playwright/test'

const BASE = process.env.BASE_URL || 'http://localhost:5199'
const browser = await chromium.launch()
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await context.newPage()
const errors = []
page.on('console', (m) => {
  if (m.type() === 'error') errors.push(m.text())
})
page.on('pageerror', (e) => errors.push(String(e)))

const steps = []
async function mark(label, ok, extra = '') {
  steps.push({ label, ok, extra })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${label}${extra ? ` · ${extra}` : ''}`)
}

await page.goto(`${BASE}/creation/studio`)
await page.evaluate(() => localStorage.removeItem('sp_script_studio_v1'))
await page.reload()
await page.waitForSelector('.ss-page')

// 1. 清掉天台铁门的高危冲突
await page.locator('.ss-flow-main', { hasText: '剧情状态' }).click()
await page.locator('.st-alert .ss-mini-btn', { hasText: '标记已解决' }).click()
await page.waitForTimeout(250)
mark('标记高危状态已解决', (await page.locator('.st-alert').count()) === 0)

// 2. 补审第 3 集
await page.locator('.ss-flow-main', { hasText: '剧本审核' }).click()
await page.waitForTimeout(250)
await page.locator('.rv-cell').nth(2).click()
await page.waitForTimeout(300)
await page.locator('.ss-review-run button', { hasText: '开始检查' }).click()
await page.waitForTimeout(400)
const ep3Status = await page.locator('.ss-review-result').innerText().catch(() => '')
mark('第 3 集补审通过', ep3Status.includes('通过'), ep3Status.split('\n')[0])
await page.keyboard.press('Escape')
await page.waitForTimeout(250)

// 3. 发起全剧审核
await page.locator('.ss-card button', { hasText: '发起全剧审核' }).first().click()
await page.waitForTimeout(500)
const seriesText = await page.locator('.rv-kpis').innerText().catch(() => '')
mark('全剧审核返回通过', seriesText.includes('通过'), seriesText.split('\n')[1] ?? '')

// 4. 定稿门禁应就绪并锁定
await page.locator('.ss-flow-main', { hasText: '剧本定稿' }).click()
await page.waitForTimeout(300)
const gateTag = await page.locator('.fd-hero').innerText()
mark('门禁四项前置已通过', gateTag.includes('4/4'), gateTag.match(/\d+\/4/)?.[0] ?? '')
await page.locator('.fd-hero button', { hasText: '去定稿锁定' }).click()
await page.waitForTimeout(300)
await page.locator('.ss-drawer-footer button, .ss-final-actions button', { hasText: '定稿并锁定正式版本' }).first().click()
await page.waitForTimeout(300)
await page.locator('.modal button', { hasText: '确认' }).click()
await page.waitForTimeout(600)
const hero = await page.locator('.fd-hero').innerText()
mark('定稿锁定成功', hero.includes('已定稿'), hero.split('\n')[1] ?? '')

// 5. 交接生产（定稿后抽屉直接切换为交接触点）
await page.locator('.ss-final-actions button', { hasText: '交接至生产工作台' }).click()
await page.waitForTimeout(500)
const drawerText = await page.locator('.ss-final-state').innerText()
mark('交接状态更新', drawerText.includes('已定稿'), drawerText.replace(/\n/g, ' '))
await page.keyboard.press('Escape')

// 6. 刷新后保留正式版本与交接状态
await page.reload()
await page.waitForSelector('.ss-page')
await page.waitForTimeout(600)
const persisted = await page.evaluate(() => document.body.innerText.includes('已定稿'))
mark('刷新后正式版本保持', persisted)

// 7. 定稿后创作区冻结
await page.locator('.ss-flow-main', { hasText: '分集剧本' }).click()
await page.waitForTimeout(350)
const frozen = await page.evaluate(() => {
  const content = document.querySelector('.ss-content')
  return {
    cls: content?.className ?? '',
    inert: content?.hasAttribute('inert') ?? false,
    bar: !!document.querySelector('.ss-lock-bar'),
    ai: !!document.querySelector('.ss-ai-locked'),
  }
})
mark('创作区已冻结', frozen.cls.includes('is-frozen') && frozen.inert && frozen.bar, JSON.stringify(frozen))
mark('助手锁定提示可见', frozen.ai)
mark('控制台无错误', errors.length === 0, errors.join(' | '))

await browser.close()
const failed = steps.filter((step) => !step.ok)
console.log(`RESULT ${steps.length - failed.length}/${steps.length} passed`)
if (failed.length) process.exitCode = 1
