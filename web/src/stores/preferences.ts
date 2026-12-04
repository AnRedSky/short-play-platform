import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

/**
 * 界面偏好：只存“用户看得见、能改变外壳行为”的开关。
 * 主题与动效同时写到根元素，设置浮层与业务页共享同一份状态。
 */
const NAV_COLLAPSED_KEY = 'sp_pref_nav_collapsed'
const REDUCE_MOTION_KEY = 'sp_pref_reduce_motion'
const THEME_KEY = 'sp_pref_theme'

export type ThemeMode = 'dark' | 'light'

export function isThemeMode(value: unknown): value is ThemeMode {
  return value === 'dark' || value === 'light'
}

function readFlag(key: string, fallback: boolean): boolean {
  try {
    const value = localStorage.getItem(key)
    return value === null ? fallback : value === '1'
  } catch {
    return fallback
  }
}

function writeFlag(key: string, value: boolean) {
  try {
    localStorage.setItem(key, value ? '1' : '0')
  } catch {
    /* 隐私模式下写入失败不影响本次会话 */
  }
}

function readTheme(): ThemeMode {
  try {
    const value = localStorage.getItem(THEME_KEY)
    return isThemeMode(value) ? value : 'dark'
  } catch {
    return 'dark'
  }
}

/** 根元素是唯一主题开关：CSS 令牌按 data-theme 覆盖，刷新首屏由 index.html 预置。 */
export function applyTheme(theme: ThemeMode) {
  if (typeof document === 'undefined') return
  document.documentElement.dataset.theme = theme
  document.documentElement.style.colorScheme = theme
}

/** 显式关闭动效时覆盖全站变量，避免只作用于外壳而设置浮层仍在过渡。 */
export function applyMotionPreference(reduced: boolean) {
  if (typeof document === 'undefined') return
  document.documentElement.dataset.motion = reduced ? 'off' : 'on'
}

export const usePreferencesStore = defineStore('preferences', () => {
  /** 导航默认折叠：刷新后仍保持上一次的手动选择。 */
  const navCollapsed = ref(readFlag(NAV_COLLAPSED_KEY, false))
  /** 动效降级：关闭 300ms 过渡，供对动效敏感的用户使用。 */
  const reduceMotion = ref(readFlag(REDUCE_MOTION_KEY, false))
  /** 主题默认沿用全站深色基线，用户选择后持久化到本机。 */
  const theme = ref<ThemeMode>(readTheme())

  watch(navCollapsed, (value) => writeFlag(NAV_COLLAPSED_KEY, value))
  watch(reduceMotion, (value) => {
    writeFlag(REDUCE_MOTION_KEY, value)
    applyMotionPreference(value)
  }, { immediate: true })
  watch(theme, (value) => {
    try {
      localStorage.setItem(THEME_KEY, value)
    } catch {
      /* 写入失败仍先应用本次主题 */
    }
    applyTheme(value)
  }, { immediate: true })

  function toggleNav() {
    navCollapsed.value = !navCollapsed.value
  }

  function setReduceMotion(value: boolean) {
    reduceMotion.value = value
  }

  function setTheme(value: ThemeMode) {
    theme.value = isThemeMode(value) ? value : 'dark'
  }

  function reset() {
    navCollapsed.value = false
    reduceMotion.value = false
    theme.value = 'dark'
  }

  return { navCollapsed, reduceMotion, theme, toggleNav, setReduceMotion, setTheme, reset }
})
