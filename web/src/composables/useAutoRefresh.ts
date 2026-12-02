import { getCurrentInstance, onBeforeUnmount, readonly, ref, watch } from 'vue'

/**
 * 只读列表的定时刷新：有进行中的任务时跑快档，空闲时跑慢档兜底。
 *
 * 平台的渲染、生成任务动辄几分钟：此前全站没有轮询，用户发起任务后表格一直停在
 * 「排队中」，只能手动刷新或切页才看到结果，很容易被当成卡死。
 *
 * 但只在「本页已知有进行中任务」时才跑表会漏一件事：任务若在另一个标签页或另一个
 * 页面发起，本页列表里还没有它，表就停了，新任务永远不会自己出现。所以这里留一个
 * 慢档兜底——空闲时也偶尔取一次，发现进行中任务后再升到快档。
 *
 * 三条兜底：页面隐藏时跳过本轮；连续失败达到上限就停（断网时不刷屏）；卸载时清表。
 */
export interface AutoRefreshOptions {
  /** 本页是否已有进行中的任务；决定用快档还是慢档。 */
  shouldRun: () => boolean
  /** 快档间隔，默认十五秒；比通知角标的二十秒稍快，任务状态变化更及时。 */
  intervalMs?: number
  /** 慢档间隔，默认六十秒；传 0 表示空闲时完全停表。 */
  idleIntervalMs?: number
  /** 连续失败几次后停表，默认三次。 */
  maxFailures?: number
}

export function useAutoRefresh(refresh: () => Promise<unknown>, options: AutoRefreshOptions) {
  const fastInterval = options.intervalMs ?? 15000
  const idleInterval = options.idleIntervalMs ?? 60000
  const maxFailures = options.maxFailures ?? 3

  /** 是否在跑表（快慢任一档）。 */
  const running = ref(false)
  /** 是否快档：模板上的「每 N 秒自动更新」只在快档展示，空闲慢档不打扰用户。 */
  const fast = ref(false)
  const skippedInBackground = ref(false)

  let timer: ReturnType<typeof setInterval> | null = null
  let currentInterval = 0
  let failures = 0
  let disposed = false

  const pageHidden = () => typeof document !== 'undefined' && document.visibilityState === 'hidden'

  function clearTimer() {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
    currentInterval = 0
    running.value = false
    fast.value = false
  }

  async function tick() {
    if (disposed) return
    if (pageHidden()) {
      skippedInBackground.value = true
      return
    }
    skippedInBackground.value = false
    try {
      await refresh()
      failures = 0
    } catch {
      // 失败由页面的失败态展示，这里只计数；连不上时别继续刷。
      failures += 1
      if (failures >= maxFailures) clearTimer()
    }
  }

  function applyInterval() {
    if (disposed || typeof setInterval === 'undefined') return
    const wanted = options.shouldRun() ? fastInterval : idleInterval
    if (wanted <= 0) {
      clearTimer()
      return
    }
    if (timer && currentInterval === wanted) return
    clearTimer()
    running.value = true
    fast.value = wanted === fastInterval
    currentInterval = wanted
    failures = 0
    timer = setInterval(() => {
      void tick()
    }, wanted)
  }

  function onVisibilityChange() {
    if (!running.value) return
    if (pageHidden()) {
      skippedInBackground.value = true
      return
    }
    // 回到前台先补一轮，不等下一个间隔。
    void tick()
  }

  if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
    document.addEventListener('visibilitychange', onVisibilityChange)
  }

  watch(
    options.shouldRun,
    () => {
      applyInterval()
    },
    { immediate: true },
  )

  // 只有挂在组件里才需要卸载清理；单独调用（如用例里）不注册生命周期。
  if (getCurrentInstance()) {
    onBeforeUnmount(() => {
      disposed = true
      clearTimer()
      if (typeof document !== 'undefined' && typeof document.removeEventListener === 'function') {
        document.removeEventListener('visibilitychange', onVisibilityChange)
      }
    })
  }

  return {
    running: readonly(running),
    fast: readonly(fast),
    skippedInBackground: readonly(skippedInBackground),
    intervalSeconds: Math.round(fastInterval / 1000),
    idleSeconds: Math.round(Math.max(idleInterval, 0) / 1000),
    stop: clearTimer,
  }
}
