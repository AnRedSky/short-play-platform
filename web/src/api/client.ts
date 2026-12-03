import { apiRequest } from './index'
import type { ApiEnvelope } from '../types/api'

export interface ListResult<T> {
  rows: T[]
  total: number
  page: number
  page_size: number
}

function query(params?: Record<string, unknown>): string {
  if (!params) return ''
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export const http = {
  async get<T>(path: string, params?: Record<string, unknown>): Promise<T> {
    const envelope = await apiRequest<ApiEnvelope<T>>(`${path}${query(params)}`)
    return envelope.data
  },
  async list<T>(path: string, params?: Record<string, unknown>): Promise<ListResult<T>> {
    const envelope = await apiRequest<ApiEnvelope<T[]>>(`${path}${query(params)}`)
    const meta = (envelope.meta ?? {}) as Record<string, number>
    return {
      rows: envelope.data ?? [],
      total: Number(meta.total ?? envelope.data?.length ?? 0),
      page: Number(meta.page ?? 1),
      page_size: Number(meta.page_size ?? envelope.data?.length ?? 0),
    }
  },
  /** 需要读后端附加结论（如最近一次校验单、阻断原因）时用，保留整段附加信息。 */
  async withMeta<T, M = Record<string, unknown>>(
    path: string,
    params?: Record<string, unknown>,
  ): Promise<{ data: T; meta: M }> {
    const envelope = await apiRequest<ApiEnvelope<T>>(`${path}${query(params)}`)
    return { data: envelope.data, meta: (envelope.meta ?? {}) as M }
  },
  async post<T>(path: string, body: unknown = {}, headers?: Record<string, string>): Promise<T> {
    const envelope = await apiRequest<ApiEnvelope<T>>(path, {
      method: 'POST',
      body: JSON.stringify(body),
      headers,
    })
    return envelope.data
  },
  /** 文件上传：表单体不做 JSON 序列化，浏览器自行补齐分界符。 */
  async postForm<T>(path: string, form: FormData): Promise<T> {
    const envelope = await apiRequest<ApiEnvelope<T>>(path, { method: 'POST', body: form })
    return envelope.data
  },
  async patch<T>(path: string, body: unknown = {}, headers?: Record<string, string>): Promise<T> {
    const envelope = await apiRequest<ApiEnvelope<T>>(path, {
      method: 'PATCH',
      body: JSON.stringify(body),
      headers,
    })
    return envelope.data
  },
  /** 直传二进制体：内容类型由调用方给定，不做 JSON 序列化也不加默认头。 */
  async put<T>(path: string, body: Blob, contentType: string): Promise<T> {
    const envelope = await apiRequest<ApiEnvelope<T>>(path, {
      method: 'PUT',
      body,
      headers: { 'Content-Type': contentType },
    })
    return envelope.data
  },
  /** 覆盖式保存的结构化请求：与二进制直传分开，避免调用方误把 JSON 当文件体传。 */
  async putJson<T>(path: string, body: unknown = {}): Promise<T> {
    const envelope = await apiRequest<ApiEnvelope<T>>(path, {
      method: 'PUT',
      body: JSON.stringify(body),
    })
    return envelope.data
  },
  /**
   * 删除类请求：后端成功时回 204 空体，这时没有信封可解。
   * 之前这里直接读 envelope.data，删除其实已经成功，界面却报「读取 data 失败」并把行留在表里。
   */
  async del<T>(path: string): Promise<T | undefined> {
    const envelope = await apiRequest<ApiEnvelope<T> | undefined>(path, { method: 'DELETE' })
    return envelope ? envelope.data : undefined
  },
}
