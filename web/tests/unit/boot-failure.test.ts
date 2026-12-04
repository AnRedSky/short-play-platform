import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { readFileSync } from 'node:fs'
import { readdirSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { ApiError, apiRequest, configureApiTokenProvider, configureApiTokenRefresher } from '../../src/api'
import { isAuthFailure, useSessionStore } from '../../src/stores/session'

/**
 * 接口不可用时的界面口径。
 *
 * 实测缺陷：后端停掉后刷新任意页面，整站只剩一屏空白——启动时读身份失败被当成
 * 「未登录」，守卫把每一个地址都重定向回登录页，连登录页自己的那次导航也被重定向，
 * 路由原地打转，页面永远渲染不出内容。这里钉住四件事：
 * 传输出错要能被识别成「连不上」；连不上不能清令牌、不能当未登录；
 * 守卫只在会话失效时回登录页；表格失败态不能退化成空态。
 */
const DATA_TABLE = readFileSync(resolve(__dirname, '../../src/components/ui/DataTable.vue'), 'utf8')
const ROUTER = readFileSync(resolve(__dirname, '../../src/router/index.ts'), 'utf8')
const LAYOUT = readFileSync(resolve(__dirname, '../../src/layouts/AppLayout.vue'), 'utf8')
const VIEWS = resolve(__dirname, '../../src/views/')

/** 递归列出页面目录下的单文件组件。 */
function walk(directory: string): string[] {
  return readdirSync(directory).flatMap((name) => {
    const target = join(directory, name)
    if (statSync(target).isDirectory()) return walk(target)
    return target.endsWith('.vue') ? [target] : []
  })
}

function memoryStorage(): Storage {
  const values = new Map<string, string>()
  return {
    get length() {
      return values.size
    },
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    key: (index) => [...values.keys()][index] ?? null,
    removeItem: (key) => void values.delete(key),
    setItem: (key, value) => void values.set(key, value),
  }
}

beforeEach(() => {
  vi.stubGlobal('localStorage', memoryStorage())
  localStorage.setItem('sp_studio_access', 'access-token')
  localStorage.setItem('sp_studio_refresh', 'refresh-token')
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  configureApiTokenProvider(undefined)
  configureApiTokenRefresher(undefined)
})

describe('传输层失败', () => {
  it('连不上服务时抛状态 0 的接口错误，而不是浏览器给的英文异常', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))

    const error = await apiRequest('/auth/me').catch((cause: unknown) => cause)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(0)
    expect((error as ApiError).code).toBe('NETWORK_UNREACHABLE')
    expect((error as ApiError).message).toContain('无法连接服务')
  })

  it('主动取消的请求照原样抛出，不伪装成连不上', async () => {
    const aborted = new Error('The operation was aborted')
    aborted.name = 'AbortError'
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(aborted)

    const error = await apiRequest('/auth/me').catch((cause: unknown) => cause)

    expect((error as Error).name).toBe('AbortError')
  })

  it('后端没给文案时兜底为中文，不把状态码拼成英文句子', () => {
    const gateway = new ApiError(500)
    const missing = new ApiError(404)

    expect(gateway.message).toContain('服务暂时不可用')
    expect(missing.message).toContain('要读取的内容不存在')
    expect(gateway.message).not.toMatch(/[A-Za-z]/)
    expect(missing.message).not.toMatch(/[A-Za-z]/)
  })
})

describe('启动时读不到身份', () => {
  it('连不上服务：留下失败说明，令牌不清，会话不就绪', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    const session = useSessionStore()

    await expect(session.refresh()).rejects.toBeInstanceOf(ApiError)

    expect(session.ready).toBe(false)
    expect(session.bootError).toContain('无法连接服务')
    expect(localStorage.getItem('sp_studio_access')).toBe('access-token')
  })

  it('会话失效：清令牌且不留下故障说明，交由登录页处理', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ error: { code: 'AUTHENTICATION_REQUIRED', message: 'expired' } }), {
        status: 401,
      }),
    )
    const session = useSessionStore()

    await expect(session.refresh()).rejects.toBeInstanceOf(ApiError)

    expect(session.ready).toBe(false)
    expect(session.bootError).toBe('')
    expect(localStorage.getItem('sp_studio_access')).toBeNull()
  })

  it('重新连接成功后清掉失败说明并就绪', async () => {
    const session = useSessionStore()
    vi.spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            data: {
              user: { id: 'u1', full_name: '测试账号', email: 'test@local' },
              organization_id: null,
              permissions: ['project.read'],
            },
          }),
          { status: 200 },
        ),
      )

    await expect(session.refresh()).rejects.toBeInstanceOf(ApiError)
    await session.retryBootstrap()

    expect(session.ready).toBe(true)
    expect(session.bootError).toBe('')
    expect(session.loading).toBe(false)
  })

  it('只有 401 算会话失效', () => {
    expect(isAuthFailure(new ApiError(401, { error: { message: 'expired' } }))).toBe(true)
    expect(isAuthFailure(new ApiError(0, { error: { message: '连不上' } }))).toBe(false)
    expect(isAuthFailure(new ApiError(500, { error: { message: '服务异常' } }))).toBe(false)
    expect(isAuthFailure(new TypeError('Failed to fetch'))).toBe(false)
  })
})

describe('守卫与外壳不再把人留在空白页', () => {
  it('守卫只在会话失效且非公开页时跳登录页', () => {
    expect(ROUTER).toContain("if (isAuthFailure(cause) && !isPublic) return { name: 'login'")
    expect(ROUTER).toMatch(/if \(isAuthFailure\(cause\) && !isPublic\) return \{ name: 'login'[\s\S]{0,200}return true/)
    expect(ROUTER).toContain("path: '/model-tags'")
  })

  it('身份没读到时不做权限判定，避免被送去无权限页', () => {
    expect(ROUTER).toMatch(/if \(isLogin\)[\s\S]{0,200}if \(!session\.ready\) return true/)
  })

  it('外壳在启动失败时给出说明与重试入口，而不是空 RouterView', () => {
    expect(LAYOUT).toContain('v-if="!showShell && !bootFailed"')
    expect(LAYOUT).toContain('v-else-if="bootFailed"')
    expect(LAYOUT).toContain('重新连接')
    expect(LAYOUT).toContain('session.retryBootstrap()')
    expect(LAYOUT).toMatch(/bootFailed[\s\S]{0,200}session\.bootError/)
  })
})

describe('表格失败态', () => {
  it('失败分支排在空态之前', () => {
    const errorBranch = DATA_TABLE.indexOf('v-else-if="error"')
    const emptyBranch = DATA_TABLE.indexOf('v-else-if="!rows.length"')
    expect(errorBranch).toBeGreaterThan(-1)
    expect(emptyBranch).toBeGreaterThan(errorBranch)
  })

  it('失败态写明原因并提供重新读取', () => {
    expect(DATA_TABLE).toContain('数据没有读取成功')
    expect(DATA_TABLE).toContain("@click=\"$emit('retry')\"")
    expect(DATA_TABLE).toContain("(event: 'retry'): void")
  })
})

describe('全站列表都接上了失败态', () => {
  /** 逐页扫一遍：只要用了表格，就必须给出失败态与重新读取，且绑定到页面上真实存在的状态与函数。 */
  const viewFiles = walk(VIEWS).filter((file) => /<DataTable\b/.test(readFileSync(file, 'utf8')))

  it('用到表格的页面都能被扫到', () => {
    expect(viewFiles.length).toBeGreaterThanOrEqual(11)
  })

  it.each(viewFiles.map((file) => [file.replace(VIEWS, ''), file]))('%s 的表格带失败态与重新读取', (_label, file) => {
    const source = readFileSync(file as string, 'utf8')
    const tables = source.match(/<DataTable\b[\s\S]*?>/g) ?? []
    expect(tables.length).toBeGreaterThan(0)
    tables.forEach((tag) => {
      expect(tag).toContain(':error=')
      expect(tag).toContain('@retry=')
    })
  })

  it.each(viewFiles.map((file) => [file.replace(VIEWS, ''), file]))('%s 的失败态绑定到已声明的状态', (_label, file) => {
    const source = readFileSync(file as string, 'utf8')
    const names = [...source.matchAll(/:error="(\w+)"/g)].map((match) => match[1])
    expect(names.length).toBeGreaterThan(0)
    names.forEach((name) => {
      expect(source).toMatch(new RegExp(`const ${name} = ref\\(`))
    })
  })

  it.each(viewFiles.map((file) => [file.replace(VIEWS, ''), file]))('%s 的重新读取指向页面上真实存在的函数', (_label, file) => {
    const source = readFileSync(file as string, 'utf8')
    const names = [...source.matchAll(/@retry="(\w+)"/g)].map((match) => match[1])
    expect(names.length).toBeGreaterThan(0)
    names.forEach((name) => {
      expect(source).toMatch(new RegExp(`(async )?function ${name}\\(|const ${name} = `))
    })
  })
})
