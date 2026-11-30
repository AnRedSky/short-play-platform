import fs from 'node:fs'
import path from 'node:path'
import { expect, test } from '@playwright/test'

const routes: Array<{ path: string; permission?: string | string[] }> = JSON.parse(
  fs.readFileSync(path.resolve('src/config/routes.json'), 'utf8'),
)
const identities = ['i-owner', 'i-ops', 'i-admin', 'i-dept', 'i-staff', 'i-auditor']

/** 守卫在页面挂载后才跑完，地址栏可能先停在被访问路径，必须等它稳定下来再判定。 */
async function settlePath(page: import('@playwright/test').Page): Promise<string> {
  let last = ''
  let stable = 0
  for (let tick = 0; tick < 30; tick += 1) {
    const current = await page.evaluate(() => location.pathname)
    stable = current === last ? stable + 1 : 0
    last = current
    if (stable >= 2) break
    await page.waitForTimeout(60)
  }
  return last
}

test.describe('权限矩阵快照', () => {
  test(`6 个身份 × ${routes.length} 条路由的可达结果稳定`, async ({ page }) => {
    test.setTimeout(900_000)
    const matrix: Record<string, Record<string, 'allow' | 'deny'>> = {}

    for (const identity of identities) {
      // 每个身份都从干净状态整页进入目标地址：单页跳转会让守卫与地址栏产生竞态。
      await page.goto('/workspace/home')
      await page.evaluate((id) => {
        localStorage.clear()
        localStorage.setItem('sp_studio_identity', id)
      }, identity)
      await page.reload()
      await expect(page.locator('main h1')).toBeVisible()
      matrix[identity] = {}

      for (const route of routes) {
        const target = route.path.startsWith('/') ? route.path : `/${route.path}`
        await page.goto(target)
        await expect(page.locator('main h1')).toBeVisible()
        const landed = await settlePath(page)
        matrix[identity][target] = landed === '/no-access' ? 'deny' : 'allow'
      }
    }

    expect(JSON.stringify(matrix, null, 2)).toMatchSnapshot('permission-matrix.json')
  })
})
