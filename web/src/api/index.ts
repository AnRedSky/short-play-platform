import type { ApiEnvelope, ApiErrorBody } from '../types/api'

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
  /** Force the development mock adapter for this call. */
  mock?: boolean
  /** Attach the bearer token (default true). */
  auth?: boolean
}

type MockHandler = (path: string, init: RequestInit) => Promise<unknown>

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').replace(/\/$/, '')

/**
 * 数据源开关：默认走真实后端；仅单元测试与端到端夹具沿用演示传输层。
 */
export type DataMode = 'mock' | 'real'
// 端到端出包由 scripts/build-e2e.mjs 注入 VITE_DATA_MODE=mock；其余场景默认真实后端。
const configuredMode = (import.meta.env.VITE_DATA_MODE ?? 'real') as DataMode
export const dataMode: DataMode = configuredMode === 'real' ? 'real' : 'mock'
export const isMockMode = dataMode === 'mock'

let mockHandler: MockHandler | undefined
let tokenProvider: (() => string | null) | undefined

export function configureApiMock(handler?: MockHandler) {
  mockHandler = handler
}

export function configureApiTokenProvider(provider?: () => string | null) {
  tokenProvider = provider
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
  const { mock = isMockMode, auth = true, ...init } = options
  if (mock) {
    if (!mockHandler) throw new Error('Mock mode was requested but no mock adapter is configured.')
    const result = await mockHandler(path, init)
    if (init.signal?.aborted) throw new DOMException('The request was aborted.', 'AbortError')
    return result as T
  }
  const response = await fetch(`${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`, {
    ...init,
    headers: buildHeaders(init, auth),
  })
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
