import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'

/**
 * 真实后端端到端：数据库 → 迁移 → 种子 → 接口服务 → 前端开发服务器 → 浏览器用例。
 * 每一步都按端口探活，失败立即退出并打印最后一段日志，避免"端到端跑在旧包上"。
 *
 * 真实供应商冒烟默认不跑：`node scripts/run-real-e2e.mjs provider` 会把
 * `E2E_PROVIDER_SMOKE=1` 传给用例，配合 `PROVIDER_SMOKE_CODE` 指向已登记的供应商。
 */

const REPO = path.resolve('..')
const WEB = process.cwd()
const DB_CONTAINER = 'short-play-e2e-db'
const DB_PORT = 55433
// 8000/8001 在本机被 Windows 保留端口段拦截（bind 报 10013），默认改用 18080，可用 E2E_API_PORT 覆盖。
const API_PORT = Number(process.env.E2E_API_PORT ?? 18080)
const WEB_PORT = Number(process.env.E2E_PORT ?? 3101)
const PYTHON = process.env.E2E_PYTHON ?? path.join(REPO, '.venv', 'Scripts', 'python.exe')
const DATABASE_URL =
  process.env.E2E_DATABASE_URL ??
  `postgresql+psycopg://postgres:postgres@127.0.0.1:${DB_PORT}/short_play_e2e`

const children = []

function run(command, args, options = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { stdio: 'inherit', ...options })
    child.on('exit', (code) =>
      code === 0 ? resolve() : reject(new Error(`${command} 退出码 ${code}`)),
    )
    child.on('error', reject)
  })
}

function start(command, args, options = {}) {
  const child = spawn(command, args, { stdio: 'ignore', ...options })
  children.push(child)
  return child
}

function stopAll() {
  for (const child of children) {
    try {
      if (process.platform === 'win32') spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'])
      else child.kill('SIGTERM')
    } catch {
      // 进程可能已退出
    }
  }
}

async function probe(url, seconds = 90) {
  const until = Date.now() + seconds * 1000
  while (Date.now() < until) {
    try {
      const response = await fetch(url)
      if (response.status < 500) return true
    } catch {
      // 还没起来
    }
    await new Promise((resolve) => setTimeout(resolve, 800))
  }
  return false
}

async function main() {
  if (!existsSync(PYTHON)) throw new Error(`找不到 Python 解释器：${PYTHON}`)

  await run('docker', ['rm', '-f', DB_CONTAINER]).catch(() => {})
  await run('docker', [
    'run',
    '-d',
    '--name',
    DB_CONTAINER,
    '-e',
    'POSTGRES_PASSWORD=postgres',
    '-e',
    'POSTGRES_DB=short_play_e2e',
    '-p',
    `${DB_PORT}:5432`,
    'postgres:16-alpine',
  ])
  await new Promise((resolve) => setTimeout(resolve, 6000))

  const backendEnv = {
    ...process.env,
    DATABASE_URL,
    PYTHONPATH: 'src',
    APP_ENV: 'dev',
    API_PORT: String(API_PORT),
  }

  await run(PYTHON, ['-m', 'alembic', 'upgrade', 'head'], { cwd: REPO, env: backendEnv })
  await run(PYTHON, ['scripts/seed_db.py', '--demo'], { cwd: REPO, env: backendEnv })

  start(PYTHON, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(API_PORT)], {
    cwd: REPO,
    env: backendEnv,
  })
  if (!(await probe(`http://127.0.0.1:${API_PORT}/openapi.json`))) {
    throw new Error(`接口服务未能在 127.0.0.1:${API_PORT} 启动`)
  }

  const viteBin = path.resolve(WEB, 'node_modules', 'vite', 'bin', 'vite.js')
  start(process.execPath, [viteBin, '--host', '127.0.0.1', '--port', String(WEB_PORT), '--strictPort'], {
    cwd: WEB,
    env: { ...process.env, VITE_API_PROXY_TARGET: `http://127.0.0.1:${API_PORT}` },
  })
  if (!(await probe(`http://127.0.0.1:${WEB_PORT}`))) {
    throw new Error(`前端开发服务器未能在 127.0.0.1:${WEB_PORT} 启动`)
  }

  const extra = process.argv.slice(2)
  const providerSmoke = extra.includes('provider')
  await run('npx', ['playwright', 'test', '--config', 'playwright.real.config.ts', ...extra], {
    cwd: WEB,
    env: {
      ...process.env,
      E2E_PORT: String(WEB_PORT),
      ...(providerSmoke ? { E2E_PROVIDER_SMOKE: '1' } : {}),
    },
    shell: true,
  })
}

main()
  .then(() => {
    stopAll()
    process.exit(0)
  })
  .catch(async (error) => {
    console.error(String(error?.message ?? error))
    stopAll()
    await run('docker', ['rm', '-f', DB_CONTAINER]).catch(() => {})
    process.exit(1)
  })
