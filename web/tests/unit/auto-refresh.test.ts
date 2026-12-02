import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { hasPendingTasks } from '../../src/composables/videoGate'
import { useAutoRefresh } from '../../src/composables/useAutoRefresh'

/**
 * 长任务的自动刷新口径。
 *
 * 实测前提：此前全站只有通知角标每二十秒刷新，任务列表没有任何轮询——发起渲染后
 * 表格一直停在「排队中」，用户只能手动刷新或切页。这里钉住四条：有进行中任务才跑表、
 * 清零就停、页面在后台不空转、连续失败停表不刷屏。
 */
function stubDocument(visibility: 'visible' | 'hidden' = 'visible') {
  const listeners = new Map<string, () => void>()
  vi.stubGlobal('document', {
    visibilityState: visibility,
    addEventListener: (type: string, handler: () => void) => void listeners.set(type, handler),
    removeEventListener: (type: string) => void listeners.delete(type),
  })
  return listeners
}

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('只在有进行中任务时刷新', () => {
  it('开关打开后按快档刷新，关闭后有兜底慢档、不会继续快刷', async () => {
    stubDocument()
    const pending = ref(false)
    const refresh = vi.fn(async () => undefined)
    const { fast, running } = useAutoRefresh(refresh, {
      shouldRun: () => pending.value,
      intervalMs: 15000,
      idleIntervalMs: 60000,
    })

    // 初值是空闲：跑慢档、不展示「每十五秒自动更新」
    expect(running.value).toBe(true)
    expect(fast.value).toBe(false)
    await vi.advanceTimersByTimeAsync(60000)
    expect(refresh).toHaveBeenCalledTimes(1)

    pending.value = true
    await nextTick()
    expect(fast.value).toBe(true)
    await vi.advanceTimersByTimeAsync(15000)
    expect(refresh).toHaveBeenCalledTimes(2)

    pending.value = false
    await nextTick()
    expect(fast.value).toBe(false)
    await vi.advanceTimersByTimeAsync(30000)
    expect(refresh).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(30000)
    expect(refresh).toHaveBeenCalledTimes(3)
  })

  it('慢档传零表示空闲时完全停表', async () => {
    stubDocument()
    const pending = ref(false)
    const refresh = vi.fn(async () => undefined)
    const { running } = useAutoRefresh(refresh, {
      shouldRun: () => pending.value,
      intervalMs: 15000,
      idleIntervalMs: 0,
    })

    expect(running.value).toBe(false)
    await vi.advanceTimersByTimeAsync(120000)
    expect(refresh).not.toHaveBeenCalled()
  })

  it('页面在后台时跳过本轮，不空转接口', async () => {
    stubDocument('hidden')
    const refresh = vi.fn(async () => undefined)
    const { skippedInBackground, running } = useAutoRefresh(refresh, {
      shouldRun: () => true,
      intervalMs: 10000,
    })

    expect(running.value).toBe(true)
    await vi.advanceTimersByTimeAsync(30000)

    expect(refresh).not.toHaveBeenCalled()
    expect(skippedInBackground.value).toBe(true)
  })

  it('回到前台立刻补一轮，不等下一个间隔', async () => {
    const listeners = stubDocument('visible')
    const refresh = vi.fn(async () => undefined)
    useAutoRefresh(refresh, { shouldRun: () => true, intervalMs: 15000 })
    await nextTick()

    // 进入后台
    ;(document as unknown as { visibilityState: string }).visibilityState = 'hidden'
    listeners.get('visibilitychange')?.()
    // 回到前台
    ;(document as unknown as { visibilityState: string }).visibilityState = 'visible'
    listeners.get('visibilitychange')?.()
    await vi.advanceTimersByTimeAsync(0)

    expect(refresh).toHaveBeenCalledTimes(1)
  })

  it('连续失败达到上限就停表，避免断网时反复请求', async () => {
    stubDocument()
    let calls = 0
    const refresh = vi.fn(async () => {
      calls += 1
      throw new Error('无法连接服务')
    })
    const { running } = useAutoRefresh(refresh, { shouldRun: () => true, intervalMs: 5000, maxFailures: 3 })
    await nextTick()

    await vi.advanceTimersByTimeAsync(30000)

    expect(calls).toBe(3)
    expect(running.value).toBe(false)
  })

  it('刷新成功会把失败计数清零，不会攒着几次旧失败停表', async () => {
    stubDocument()
    let attempt = 0
    const refresh = vi.fn(async () => {
      attempt += 1
      if (attempt === 1) throw new Error('偶发失败')
      return undefined
    })
    const { running } = useAutoRefresh(refresh, { shouldRun: () => true, intervalMs: 5000, maxFailures: 2 })
    await nextTick()

    await vi.advanceTimersByTimeAsync(5000) // 失败一次
    await vi.advanceTimersByTimeAsync(5000) // 成功，清零
    await vi.advanceTimersByTimeAsync(5000) // 再成功

    expect(refresh).toHaveBeenCalledTimes(3)
    expect(running.value).toBe(true)
  })
})

describe('任务队列的进行中判定', () => {
  it('待执行、排队中、执行中都算进行中', () => {
    expect(hasPendingTasks([{ status: '待执行' }])).toBe(true)
    expect(hasPendingTasks([{ status: '排队中' }])).toBe(true)
    expect(hasPendingTasks([{ status: '执行中' }])).toBe(true)
  })

  it('完成、失败、取消之后不再盯表', () => {
    expect(hasPendingTasks([{ status: '已完成' }, { status: '失败' }, { status: '已取消' }])).toBe(false)
    expect(hasPendingTasks([])).toBe(false)
    expect(hasPendingTasks([{}])).toBe(false)
  })
})
