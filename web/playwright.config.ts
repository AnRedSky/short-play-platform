import { defineConfig, devices } from '@playwright/test'

// 4173 在部分 Windows 机器上落在 Hyper-V 保留端口段，允许用 E2E_PORT 覆盖。
const PORT = Number(process.env.E2E_PORT ?? 4173)
const BASE = `http://127.0.0.1:${PORT}`

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  snapshotPathTemplate: '{testDir}/__snapshots__/{testFileName}/{arg}{ext}',
  use: {
    baseURL: BASE,
    trace: 'on-first-retry',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  ...(process.env.E2E_EXTERNAL_SERVER
    ? {}
    : {
        webServer: {
          command: `npx vite preview --host 127.0.0.1 --port ${PORT} --strictPort`,
          url: BASE,
          reuseExistingServer: !process.env.CI,
          timeout: 120_000,
        },
      }),
})
