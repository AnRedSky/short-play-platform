import { defineConfig, devices } from '@playwright/test'

/**
 * 真实后端端到端：不启预览服务，前端由 `scripts/run-real-e2e.mjs` 起的开发服务器提供，
 * 开发服务器把 /api 代到真实后端，因此浏览器只面对一个源。
 */
const PORT = Number(process.env.E2E_PORT ?? 3101)
const BASE = process.env.E2E_BASE_URL ?? `http://127.0.0.1:${PORT}`

export default defineConfig({
  testDir: './tests/real',
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: BASE,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
