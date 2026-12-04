import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { usePreferencesStore } from '../../src/stores/preferences'

function memoryStorage(): Storage {
  const values = new Map<string, string>()
  return {
    get length() {
      return values.size
    },
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    key: (index) => [...values.keys()][index] ?? null,
    removeItem: (key) => void values.delete(key),
    setItem: (key, value) => void values.set(key, value),
  }
}

const NAV_KEY = 'sp_pref_nav_collapsed'
const MOTION_KEY = 'sp_pref_reduce_motion'
const THEME_KEY = 'sp_pref_theme'

const root = { dataset: {} as Record<string, string>, style: {} as Record<string, string> }

const fresh = () => {
  setActivePinia(createPinia())
  return usePreferencesStore()
}

describe('界面偏好', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage())
    vi.stubGlobal('document', { documentElement: root })
    root.dataset = {}
    root.style = {}
  })

  it('默认展开导航、保留动效、使用深色主题', () => {
    const prefs = fresh()
    expect(prefs.navCollapsed).toBe(false)
    expect(prefs.reduceMotion).toBe(false)
    expect(prefs.theme).toBe('dark')
    expect(root.dataset.theme).toBe('dark')
  })

  it('折叠开关立即生效并写入本地存储', async () => {
    const prefs = fresh()
    prefs.toggleNav()
    expect(prefs.navCollapsed).toBe(true)
    await nextTick()
    expect(localStorage.getItem(NAV_KEY)).toBe('1')
  })

  it('刷新后恢复折叠、降动效与主题偏好', () => {
    localStorage.setItem(NAV_KEY, '1')
    localStorage.setItem(MOTION_KEY, '1')
    localStorage.setItem(THEME_KEY, 'light')
    const prefs = fresh()
    expect(prefs.navCollapsed).toBe(true)
    expect(prefs.reduceMotion).toBe(true)
    expect(prefs.theme).toBe('light')
    expect(root.dataset.theme).toBe('light')
    expect(root.dataset.motion).toBe('off')
  })

  it('切换主题立即写入根节点与本地存储', async () => {
    const prefs = fresh()
    prefs.setTheme('light')
    await nextTick()
    expect(prefs.theme).toBe('light')
    expect(root.dataset.theme).toBe('light')
    expect(root.style.colorScheme).toBe('light')
    expect(localStorage.getItem(THEME_KEY)).toBe('light')
  })

  it('未知主题值回退深色，避免写入脏值', async () => {
    const prefs = fresh()
    prefs.setTheme('sepia' as never)
    await nextTick()
    expect(prefs.theme).toBe('dark')
    expect(localStorage.getItem(THEME_KEY)).toBe('dark')
  })

  it('恢复默认会同时清掉导航、动效与主题', async () => {
    const prefs = fresh()
    prefs.toggleNav()
    prefs.setReduceMotion(true)
    prefs.setTheme('light')
    await nextTick()
    expect(localStorage.getItem(NAV_KEY)).toBe('1')
    expect(localStorage.getItem(MOTION_KEY)).toBe('1')
    expect(localStorage.getItem(THEME_KEY)).toBe('light')

    prefs.reset()
    await nextTick()
    expect(prefs.navCollapsed).toBe(false)
    expect(prefs.reduceMotion).toBe(false)
    expect(prefs.theme).toBe('dark')
    expect(localStorage.getItem(NAV_KEY)).toBe('0')
    expect(localStorage.getItem(MOTION_KEY)).toBe('0')
    expect(localStorage.getItem(THEME_KEY)).toBe('dark')
  })
})
