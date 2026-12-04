/** 设置分区标识：页面、浮层与账号菜单共用同一套取值，避免字符串各写一遍。 */
export type SettingsSection =
  | 'profile'
  | 'security'
  | 'appearance'
  | 'models'
  | 'navigation'
  | 'data'
  | 'about'
