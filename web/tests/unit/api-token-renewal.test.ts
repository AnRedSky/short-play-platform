import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  apiRequest,
  configureApiTokenProvider,
  configureApiTokenRefresher,
} from '../../src/api'

/**
 * 访问令牌只有 15 分钟，剪辑一集的时长常常超过它。
 * 这里钉住三条口径：过期能续一次并重放、续不上只报一次错、不可重放的请求体不重放。
 */
afterEach(() => {
  vi.restoreAllMocks()
  configureApiTokenProvider(undefined)
  configureApiTokenRefresher(undefined)
})

function ok(payload: unknown) {
  return new Response(JSON.stringify(payload), { status: 200 })
}

function unauthorized() {
  return new Response(
    JSON.stringify({
      error: { code: 'AUTHENTICATION_REQUIRED', message: 'Invalid or expired access token' },
    }),
    { status: 401 },
  )
}

describe('访问令牌自动续期', () => {
  it('过期后续期一次并重放请求', async () => {
    let token = 'stale-token'
    configureApiTokenProvider(() => token)
    const refresher = vi.fn(async () => {
      token = 'fresh-token'
      return token
    })
    configureApiTokenRefresher(refresher)
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(ok({ data: { duration_ms: 2050 } }))

    const result = await apiRequest<{ data: { duration_ms: number } }>(
      '/timelines/TL-1/finecut',
      { method: 'PUT', body: JSON.stringify({ items: [] }) },
    )

    expect(result).toEqual({ data: { duration_ms: 2050 } })
    expect(refresher).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    const retryHeaders = fetchMock.mock.calls[1]?.[1]?.headers as Headers
    expect(retryHeaders.get('Authorization')).toBe('Bearer fresh-token')
  })

  it('续期拿不到令牌时只报一次 401，不重放', async () => {
    configureApiTokenProvider(() => 'stale-token')
    const refresher = vi.fn(async () => null)
    configureApiTokenRefresher(refresher)
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(unauthorized())

    await expect(apiRequest('/auth/me')).rejects.toMatchObject({ status: 401 })
    expect(refresher).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('续期后仍然 401 时不循环重试', async () => {
    configureApiTokenProvider(() => 'stale-token')
    configureApiTokenRefresher(async () => 'fresh-token')
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(unauthorized())

    await expect(apiRequest('/auth/me')).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('不可重放的请求体（表单）不触发续期重放', async () => {
    configureApiTokenProvider(() => 'stale-token')
    const refresher = vi.fn(async () => 'fresh-token')
    configureApiTokenRefresher(refresher)
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(unauthorized())

    const form = new FormData()
    form.set('file', 'x')

    await expect(apiRequest('/assets', { method: 'POST', body: form })).rejects.toMatchObject({
      status: 401,
    })
    expect(refresher).not.toHaveBeenCalled()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
