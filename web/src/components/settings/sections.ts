/** 设置分区标识：浮层、深链与账号菜单共用同一套取值，运行时也要能校验。 */
export const SETTINGS_SECTION_KEYS = [
  'profile',
  'security',
  'appearance',
  'models',
  'navigation',
  'data',
  'about',
] as const

export type SettingsSection = (typeof SETTINGS_SECTION_KEYS)[number]

export function isSettingsSection(value: unknown): value is SettingsSection {
  return typeof value === 'string' && (SETTINGS_SECTION_KEYS as readonly string[]).includes(value)
}
