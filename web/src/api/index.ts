import type { ApiEnvelope, ApiErrorBody } from '../types/api'
import { resolveProjectPath } from '../services/projects/registry'

/**
 * 后端没有给文案时的兜底。
 *
 * 网关层最常见的失败（后端没起、代理拿到 500、路径打错）并不带接口错误体，
 * 此前直接把状态码拼成英文句子甩到界面上，用户既看不懂也不知道该怎么办。
 */
function fallbackMessage(status: number): string {
  if (status === 0) return '无法连接服务：请确认后端已启动，或网络是否中断'
  if (status === 401) return '登录状态已失效，请重新登录'
  if (status === 403) return '当前账号没有这一步的权限，请联系管理员在「组织与成员 · 角色与权限」授予'
  if (status >= 500) return `服务暂时不可用（状态码 ${status}），请稍后重新连接`
  if (status === 404) return '要读取的内容不存在（状态码 404），可能已被删除'
  return `请求未被执行（状态码 ${status}）`
}

/** 后端少数接口回的是英文原因（如未登录时的 Authentication required）：界面只说中文。 */
function hasChinese(text: string): boolean {
  return /[\u4e00-\u9fa5]/.test(text)
}

/** 有中文原因就用后端的原话；英文或空原因一律换成中文兜底，避免中英混排。 */
function resolveMessage(status: number, message?: string): string {
  if (message && hasChinese(message)) return message
  return fallbackMessage(status)
}

export class ApiError extends Error {
  readonly status: number
  readonly code?: string
  readonly details?: unknown
  readonly requestId?: string

  constructor(status: number, body?: ApiErrorBody) {
    super(resolveMessage(status, body?.error?.message))
    this.name = 'ApiError'
    this.status = status
    this.code = body?.error?.code
    this.details = body?.error?.details
    this.requestId = body?.error?.request_id
  }
}

export interface ApiRequestOptions extends RequestInit {
  /** Attach the bearer token (default true). */
  auth?: boolean
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').replace(/\/$/, '')

let tokenProvider: (() => string | null) | undefined
let tokenRefresher: (() => Promise<string | null>) | undefined

export function configureApiTokenProvider(provider?: () => string | null) {
  tokenProvider = provider
}

/**
 * 访问令牌过期时的续期入口。
 *
 * 访问令牌只有 15 分钟，剪辑一集动辄超过这个时长，过期后所有读写都会 401，
 * 页面上的表现是「点保存没反应」。这里登记一次续期回调，命中 401 就续一次令牌
 * 并只重放一次请求；续不上就照原样抛 401，由调用方按未登录处理。
 */
export function configureApiTokenRefresher(refresher?: () => Promise<string | null>) {
  tokenRefresher = refresher
}

/** 只有字符串或空请求体可以安全重放：流与表单体读过一次就没了。 */
function replayable(body: BodyInit | null | undefined): boolean {
  return body === undefined || body === null || typeof body === 'string'
}

function buildHeaders(init: RequestInit, auth: boolean) {
  const headers = new Headers(init.headers)
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  headers.set('Accept', 'application/json')
  const token = auth ? tokenProvider?.() : null
  if (token) headers.set('Authorization', `Bearer ${token}`)
  return headers
}

async function parseError(response: Response) {
  let body: ApiErrorBody | undefined
  try {
    body = (await response.json()) as ApiErrorBody
  } catch {
    // Non-JSON gateway response: the status code is the whole error.
  }
  return new ApiError(response.status, body)
}

/**
 * 传输层失败的归一。
 *
 * 连不上服务时 `fetch` 抛的是浏览器原文的 `TypeError`，上层拿到的既不是接口错误、
 * 也没有状态码，只能当「未知异常」处理：登录态校验会被误判成「未登录」，
 * 页面要么跳走要么白屏，用户看不到「现在连不上服务」这句实话。
 * 这里统一成状态 0 的接口错误，让调用方能识别「连不上」并给出重试入口。
 */
async function sendWithTransportGuard(send: () => Promise<Response>): Promise<Response> {
  try {
    return await send()
  } catch (cause) {
    if (cause instanceof Error && cause.name === 'AbortError') throw cause
    throw new ApiError(0, {
      error: { code: 'NETWORK_UNREACHABLE', message: '无法连接服务：请确认后端已启动，或网络是否中断' },
    })
  }
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const { auth = true, ...init } = options
  const resolved = await resolveProjectPath(path)
  const url = `${API_BASE_URL}${resolved.startsWith('/') ? resolved : `/${resolved}`}`
  const send = () => sendWithTransportGuard(() => fetch(url, { ...init, headers: buildHeaders(init, auth) }))
  let response = await send()
  if (response.status === 401 && auth && tokenRefresher && replayable(init.body)) {
    const renewed = await tokenRefresher()
    if (renewed) response = await send()
  }
  if (!response.ok) throw await parseError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export const apiGet = <T>(path: string, options: ApiRequestOptions = {}) =>
  apiRequest<ApiEnvelope<T>>(path, options)

export const apiPost = <T, B>(path: string, body: B, options: ApiRequestOptions = {}) =>
  apiRequest<ApiEnvelope<T>>(path, { ...options, method: 'POST', body: JSON.stringify(body) })

export const apiPatch = <T, B>(path: string, body: B, options: ApiRequestOptions = {}) =>
  apiRequest<ApiEnvelope<T>>(path, { ...options, method: 'PATCH', body: JSON.stringify(body) })

/** Download a protected binary resource without attempting to parse it as JSON. */
export async function apiDownload(path: string, options: Pick<ApiRequestOptions, 'signal' | 'auth'> = {}): Promise<Blob> {
  const response = await sendWithTransportGuard(() =>
    fetch(`${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`, {
      signal: options.signal,
      headers: buildHeaders({}, options.auth !== false),
    }),
  )
  if (!response.ok) throw await parseError(response)
  return response.blob()
}
