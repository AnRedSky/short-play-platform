import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { http } from '../api/client'
import { ApiError, apiRequest } from '../api'
import type { ApiEnvelope } from '../types/api'
/**
 * 角色中文名只留一份：`config/permissions.ts` 是唯一来源。
 * 这里再存一张表，就会出现同一角色两个名字、顶栏与角色页各说各话。
 */
import { ROLE_LABELS } from '../config/permissions'

interface Identity {
  id: string
  role: string
  userId: string
  name: string
  fullName: string
  nickname: string
  email: string
  dept: string
  avatar?: string
  platform?: boolean
}

/** 真实后端 `/auth/me` 的回执：账号、组织、生效权限与角色。 */
interface MePayload {
  user: { id: string; full_name: string; nickname?: string; email: string; is_active?: boolean }
  organization_id: string | null
  permissions: string[]
  roles?: string[]
  password_min_length?: number
}

interface TokenPayload {
  access_token: string
  token_type: string
  expires_in: number
  refresh_token: string
}

export interface OwnProfilePatch {
  full_name?: string
  nickname?: string
}

export interface PasswordChangePayload {
  current_password: string
  new_password: string
}

const ACCESS_KEY = 'sp_studio_access'
const REFRESH_KEY = 'sp_studio_refresh'

let renewal: Promise<string | null> | null = null

/**
 * 用刷新令牌换一个新的访问令牌。
 *
 * 访问令牌只有 15 分钟，剪辑一集往往超过这个时长；并发请求共用同一次续期，
 * 避免同一条会话被刷出多条。续期失败说明会话确实失效，清掉本地令牌并按未登录处理。
 */
export async function renewAccessToken(): Promise<string | null> {
  if (renewal) return renewal
  const refreshToken = localStorage.getItem(REFRESH_KEY)
  if (!refreshToken) return null
  renewal = (async () => {
    try {
      const response = await apiRequest<ApiEnvelope<TokenPayload>>('/auth/refresh', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: refreshToken }),
        auth: false,
      })
      saveTokensDirect(response.data)
      return response.data.access_token
    } catch {
      clearTokensDirect()
      return null
    } finally {
      renewal = null
    }
  })()
  return renewal
}

function saveTokensDirect(tokens: TokenPayload) {
  localStorage.setItem(ACCESS_KEY, tokens.access_token)
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
}

function clearTokensDirect() {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

/** 会话失效（令牌过期或被撤销）与「连不上服务」必须分开：只有前者才该回登录页。 */
export function isAuthFailure(cause: unknown): boolean {
  return cause instanceof ApiError && cause.status === 401
}

export const useSessionStore = defineStore('session', () => {
  const identity = ref<Identity | null>(null)
  const permissions = ref<string[]>([])
  const passwordMinLength = ref(10)
  const loading = ref(false)
  const ready = ref(false)
  const error = ref('')
  /**
   * 启动时读取身份失败的说明。
   *
   * 有令牌但连不上服务时，会话永远到不了「就绪」，此前的表现是全站空白；
   * 这里把原因留下来，交给外壳给出可见说明与重试入口。
   */
  const bootError = ref('')

  const name = computed(() => identity.value?.name ?? '未登录')
  const shortName = computed(() => name.value.split(' · ')[0])
  const roleName = computed(() => {
    const code = identity.value?.role ?? ''
    return code ? ROLE_LABELS[code] ?? code : '—'
  })
  /** 只有持有令牌才去恢复会话，避免首屏拿 401 换一次白屏。 */
  const hasCredentials = computed(() => Boolean(localStorage.getItem(ACCESS_KEY)))

  /** 单个权限码或候选集合：集合内任一命中即视为有权限，与路由 beforeEach 同口径。 */
  function can(permission?: string | string[] | null): boolean {
    if (!permission) return true
    const list = Array.isArray(permission) ? permission : [permission]
    return list.some((item) => permissions.value.includes(item))
  }

  function saveTokens(tokens: TokenPayload) {
    localStorage.setItem(ACCESS_KEY, tokens.access_token)
    localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
  }

  function clearTokens() {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  }

  /** `/auth/me` 是账号口径，页面需要的是身份口径：在这里做唯一一次投影。 */
  function applyMe(me: MePayload) {
    const fullName = me.user.full_name || me.user.email
    const nickname = (me.user.nickname || '').trim()
    identity.value = {
      id: me.user.id,
      role: me.roles?.[0] ?? '',
      userId: me.user.id,
      name: nickname || fullName,
      fullName,
      nickname,
      email: me.user.email,
      dept: '',
    }
    permissions.value = me.permissions ?? []
    passwordMinLength.value = me.password_min_length ?? 10
    bootError.value = ''
    ready.value = true
  }

  async function loginWithPassword(email: string, password: string) {
    loading.value = true
    error.value = ''
    try {
      const response = await apiRequest<ApiEnvelope<TokenPayload>>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
        auth: false,
      })
      saveTokens(response.data)
      await refresh()
    } catch (cause) {
      clearTokens()
      error.value =
        cause instanceof ApiError && cause.status === 401
          ? '账号或口令不正确'
          : cause instanceof ApiError
            ? cause.message
            : '登录失败，请检查后端服务是否可用'
      throw cause
    } finally {
      loading.value = false
    }
  }

  async function refresh() {
    try {
      applyMe(await http.get<MePayload>('/auth/me'))
    } catch (cause) {
      if (isAuthFailure(cause)) {
        clearTokens()
        identity.value = null
        permissions.value = []
        bootError.value = ''
        ready.value = false
      } else {
        // 连不上服务、服务端 5xx 都不是「没登录」：令牌要留着，原因要说清。
        bootError.value =
          cause instanceof ApiError ? cause.message : '无法连接服务：请确认后端已启动，或网络是否中断'
        ready.value = false
      }
      throw cause
    }
  }

  /** 故障页上的「重新连接」：失败原因继续留在 bootError 里，由外壳展示。 */
  async function retryBootstrap() {
    loading.value = true
    bootError.value = ''
    try {
      await refresh()
    } catch {
      // refresh 已把原因写进 bootError
    } finally {
      loading.value = false
    }
  }

  /** 保存本人资料后直接用回执刷新身份，顶栏与账号菜单无需整页重载。 */
  async function updateProfile(patch: OwnProfilePatch) {
    applyMe(await http.patch<MePayload>('/auth/me/profile', patch))
  }

  /**
   * 换密后后端只保留当前设备的新会话：先把新令牌写入本地，再回读身份。
   * 旧刷新令牌已在服务端作废，不需要额外清理。
   */
  async function changePassword(payload: PasswordChangePayload) {
    const response = await apiRequest<ApiEnvelope<TokenPayload>>('/auth/me/password', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
    saveTokens(response.data)
    await refresh()
  }

  async function logout() {
    const refreshToken = localStorage.getItem(REFRESH_KEY)
    try {
      if (refreshToken) await http.post('/auth/logout', { refresh_token: refreshToken })
    } finally {
      clearTokens()
      identity.value = null
      permissions.value = []
      ready.value = false
    }
  }

  function isForbidden(cause: unknown): boolean {
    return cause instanceof ApiError && cause.status === 403
  }

  return {
    identity,
    permissions,
    loading,
    ready,
    error,
    bootError,
    name,
    shortName,
    roleName,
    passwordMinLength,
    hasCredentials,
    can,
    loginWithPassword,
    refresh,
    retryBootstrap,
    updateProfile,
    changePassword,
    logout,
    isForbidden,
  }
})
