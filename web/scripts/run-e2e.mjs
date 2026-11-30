import { spawn } from 'node:child_process'
import path from 'node:path'

const PORT = Number(process.env.E2E_PORT ?? 4173)
const BASE = `http://127.0.0.1:${PORT}`
const npx = 'npx'

async function ready() {
  try {
    const res = await fetch(BASE)
    return res.status < 500
  } catch {
    return false
  }
}

async function waitForServer(seconds = 40) {
  const until = Date.now() + seconds * 1000
  while (Date.now() < until) {
    if (await ready()) return true
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  return false
}

function stop(server) {
  if (!server) return
  try {
    if (process.platform === 'win32') {
      process.kill(server.pid)
    } else {
      process.kill(-server.pid, 'SIGTERM')
    }
  } catch {
    // 进程可能已自行退出
  }
}

let server = null
const viteBin = path.resolve('node_modules/vite/bin/vite.js')

/** 预览服务只读 dist：不重新构建就会拿旧包跑端到端，权限与路由改动都会失效。 */
async function build() {
  await new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [viteBin, 'build'], { stdio: 'inherit' })
    child.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`构建失败，退出码 ${code}`))))
  })
}

if (!process.env.E2E_SKIP_BUILD) {
  await build()
}

if (!(await ready())) {
  server = spawn(process.execPath, [viteBin, 'preview', '--host', '127.0.0.1', '--port', String(PORT), '--strictPort'], {
    stdio: 'ignore',
    detached: process.platform !== 'win32',
  })
  if (!(await waitForServer())) {
    stop(server)
    console.error(`预览服务未能在 ${BASE} 启动`)
    process.exit(1)
  }
}

const test = spawn(npx, ['playwright', 'test', ...process.argv.slice(2)], {
  stdio: 'inherit',
  shell: true,
  env: { ...process.env, E2E_EXTERNAL_SERVER: '1' },
})

const shutdown = () => {
  stop(server)
  process.exit(130)
}
process.on('SIGINT', shutdown)
process.on('SIGTERM', shutdown)

test.on('exit', (code) => {
  stop(server)
  process.exit(code ?? 1)
})
