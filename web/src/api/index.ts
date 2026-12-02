import type { ApiEnvelope, ApiErrorBody } from '../types/api'
import { resolveProjectPath } from '../services/projects/registry'

export class ApiError extends Error {
  readonly status: number
  readonly code?: string
  readonly details?: unknown
  readonly requestId?: string

  constructor(status: number, body?: ApiErrorBody) {
    super(body?.error?.message ?? `API request failed (${status})`)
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

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const { auth = true, ...init } = options
  const resolved = await resolveProjectPath(path)
  const url = `${API_BASE_URL}${resolved.startsWith('/') ? resolved : `/${resolved}`}`
  const send = () => fetch(url, { ...init, headers: buildHeaders(init, auth) })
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
  const response = await fetch(`${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`, {
    signal: options.signal,
    headers: buildHeaders({}, options.auth !== false),
  })
  if (!response.ok) throw await parseError(response)
  return response.blob()
}
