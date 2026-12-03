import { afterEach, describe, expect, it, vi } from 'vitest'
import { http } from '../../src/api/client'

/**
 * 删除接口成功时回 204 空体：这里钉住「没有信封也要算成功」，
 * 否则删除已经落库，界面却报读取失败并把行留在表里。
 */
afterEach(() => {
  vi.restoreAllMocks()
})

describe('删除请求与空响应', () => {
  it('204 空体按成功处理，返回未定义', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(null, { status: 204 }))
    await expect(http.del('/organizations/departments/x')).resolves.toBeUndefined()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(String(fetchMock.mock.calls[0]?.[1]?.method)).toBe('DELETE')
  })

  it('带回执的删除仍取信封里的数据', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ data: { id: 'x', deleted: true } }), { status: 200 }),
    )
    await expect(http.del('/things/x')).resolves.toEqual({ id: 'x', deleted: true })
  })
})
