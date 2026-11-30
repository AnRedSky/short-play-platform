import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiRequest, configureApiTokenProvider } from '../../src/api'

afterEach(() => {
  vi.restoreAllMocks()
  configureApiTokenProvider(undefined)
})

describe('API request pipeline', () => {
  it('injects bearer token and returns JSON response', async () => {
    configureApiTokenProvider(() => 'test-token')
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ data: { ok: true } }), { status: 200 }))
    const result = await apiRequest<{ ok: boolean }>('/health')
    expect(result).toEqual({ data: { ok: true } })
    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers
    expect(headers.get('Authorization')).toBe('Bearer test-token')
  })

  it('skips the token when a call opts out of authentication', async () => {
    configureApiTokenProvider(() => 'test-token')
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ data: {} }), { status: 200 }))
    await apiRequest('/auth/login', { method: 'POST', body: '{}', auth: false })
    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers
    expect(headers.get('Authorization')).toBeNull()
  })

  it('normalizes documented API errors', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { code: 'PERMISSION_DENIED', message: 'Forbidden', request_id: 'req-1' },
        }),
        { status: 403 },
      ),
    )
    await expect(apiRequest('/private')).rejects.toMatchObject({
      name: 'ApiError',
      status: 403,
      code: 'PERMISSION_DENIED',
      requestId: 'req-1',
    })
  })

  it('returns undefined for no-content responses', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }))
    await expect(apiRequest<void>('/resource', { method: 'DELETE' })).resolves.toBeUndefined()
  })

  it('passes AbortSignal to fetch so project switches can cancel network requests', async () => {
    const controller = new AbortController()
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ data: { ok: true } }), { status: 200 }))
    await apiRequest('/project-data', { signal: controller.signal })
    expect(fetchMock.mock.calls[0]?.[1]?.signal).toBe(controller.signal)
  })

  it('propagates aborts instead of returning a stale response', async () => {
    const controller = new AbortController()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => {
      controller.abort()
      throw new DOMException('The request was aborted.', 'AbortError')
    })
    await expect(apiRequest('/project-data', { signal: controller.signal })).rejects.toMatchObject({
      name: 'AbortError',
    })
  })
})
