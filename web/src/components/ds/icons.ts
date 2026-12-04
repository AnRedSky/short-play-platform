/** 图标图形集中管理：只放内部静态路径，页面与布局通过 AppIcon 引用。 */
export type IconName =
  | 'home'
  | 'workbench'
  | 'assets'
  | 'plugins'
  | 'settings'
  | 'menu'
  | 'close'
  | 'collapse'
  | 'expand'
  | 'bell'
  | 'index'
  | 'search'
  | 'arrow'
  | 'script'
  | 'cast'
  | 'storyboard'
  | 'video'
  | 'voice'
  | 'cut'
  | 'save'
  | 'play'
  | 'pause'
  | 'eye'
  | 'download'
  | 'resource'
  | 'panel'
  | 'idea'
  | 'story'
  | 'plot'
  | 'state'
  | 'episodes'
  | 'review'
  | 'deliver'
  | 'history'
  | 'spark'
  | 'lock'
  | 'check'
  | 'warning'
  | 'plus'
  | 'edit'
  | 'target'
  | 'layers'
  | 'compare'
  | 'logout'

export const ICON_PATHS: Record<IconName, string> = {
  home: '<path d="M3.5 10.6 12 3.5l8.5 7.1"/><path d="M5.5 9.4V20.5h13V9.4"/><path d="M10 20.5v-5.1h4v5.1"/>',
  workbench:
    '<rect x="3.5" y="4.5" width="7" height="15" rx="1.4"/><rect x="13.5" y="4.5" width="7" height="9" rx="1.4"/><path d="M5.6 8.2h2.8M5.6 11h2.8M15.6 8.2h2.8"/>',
  assets:
    '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="8.8" cy="9.6" r="1.7"/><path d="m5.2 17.2 4.1-4.6 2.9 3 2.4-2.3 4.2 3.9"/>',
  plugins: '<path d="M9 3.4v4.9M15 3.4v4.9"/><path d="M6.4 8.3h11.2v3.1a5.6 5.6 0 0 1-11.2 0z"/><path d="M12 17v3.6"/>',
  settings:
    '<circle cx="12" cy="12" r="3.1"/><path d="M12 3.6v2.1M12 18.3v2.1M4.9 7.5l1.9 1.1M17.2 15.4l1.9 1.1M4.9 16.5l1.9-1.1M17.2 8.6l1.9-1.1"/>',
  menu: '<path d="M4 7.2h16M4 12h16M4 16.8h16"/>',
  close: '<path d="m5.8 5.8 12.4 12.4M18.2 5.8 5.8 18.2"/>',
  collapse: '<path d="M15.2 4.6 7.8 12l7.4 7.4"/>',
  expand: '<path d="M8.8 4.6 16.2 12l-7.4 7.4"/>',
  bell: '<path d="M6.2 9.3a5.8 5.8 0 0 1 11.6 0c0 4.5 1.9 5.8 1.9 5.8H4.3s1.9-1.3 1.9-5.8"/><path d="M9.6 18.4a2.5 2.5 0 0 0 4.8 0"/>',
  index:
    '<rect x="4" y="4" width="6.4" height="6.4" rx="1.2"/><rect x="13.6" y="4" width="6.4" height="6.4" rx="1.2"/><rect x="4" y="13.6" width="6.4" height="6.4" rx="1.2"/><rect x="13.6" y="13.6" width="6.4" height="6.4" rx="1.2"/>',
  search: '<circle cx="10.8" cy="10.8" r="5.9"/><path d="m15.2 15.2 4.2 4.2"/>',
  arrow: '<path d="M5.5 12h12.5"/><path d="m13.6 7.5 4.4 4.5-4.4 4.5"/>',
  script: '<path d="M5.5 3.6h9.2l3.3 3.3v13.5H5.5z"/><path d="M14.2 3.6v3.6h3.6"/><path d="M8.2 11h7.2M8.2 14.6h7.2M8.2 18h4.4"/>',
  cast: '<circle cx="9" cy="8.4" r="3.1"/><path d="M3.6 19.2c0-2.9 2.7-4.7 5.4-4.7s5.4 1.8 5.4 4.7"/><path d="M16.4 6.4v6.2M13.3 9.5h6.2"/>',
  storyboard:
    '<rect x="3.4" y="5" width="7.2" height="6" rx="1.1"/><rect x="13.4" y="5" width="7.2" height="6" rx="1.1"/><rect x="3.4" y="14" width="7.2" height="6" rx="1.1"/><rect x="13.4" y="14" width="7.2" height="6" rx="1.1"/>',
  video: '<rect x="3.4" y="5.2" width="17.2" height="13.6" rx="1.6"/><path d="m10.4 9.2 5 2.8-5 2.8z"/>',
  voice:
    '<path d="M4 9.4v5.2M7.6 6.8v10.4M11.2 4.4v15.2M14.8 8v8M18.4 10.4v3.2M22 11.2v1.6"/>',
  cut: '<path d="m6.4 4.4 11.2 15.2M17.6 4.4 6.4 19.6"/><circle cx="4.8" cy="5.6" r="1.9"/><circle cx="4.8" cy="18.4" r="1.9"/>',
  save: '<path d="M5 4.6h11.6L20 8.4v11H5z"/><path d="M8.2 4.6v4.6h7.2V4.6M8.2 19.4v-5h7.6v5"/>',
  play: '<path d="M7.2 4.8 19 12 7.2 19.2z"/>',
  pause: '<path d="M8.4 4.8v14.4M15.6 4.8v14.4"/>',
  eye: '<path d="M2.8 12s3.5-6 9.2-6 9.2 6 9.2 6-3.5 6-9.2 6-9.2-6-9.2-6z"/><circle cx="12" cy="12" r="2.6"/>',
  download: '<path d="M12 4v10.4"/><path d="m7.8 10.6 4.2 4.4 4.2-4.4"/><path d="M4.6 18.6h14.8"/>',
  resource:
    '<rect x="3.4" y="4.4" width="17.2" height="15.2" rx="1.6"/><path d="M14.4 4.4v15.2"/><path d="M16.8 8.4h2.4M16.8 12h2.4M16.8 15.6h2.4"/>',
  panel: '<rect x="3.4" y="4.6" width="17.2" height="14.8" rx="1.6"/><path d="M3.4 9.2h17.2"/>',
  idea: '<path d="M9.2 18.2h5.6"/><path d="M10 21h4"/><path d="M12 3.4a5.4 5.4 0 0 0-3.1 9.8c.6.5 1 1.2 1 2h4.2c0-.8.4-1.5 1-2A5.4 5.4 0 0 0 12 3.4z"/>',
  story: '<path d="M4.4 5.2c2.6-1.2 5.2-1.2 7.6.4v14c-2.4-1.6-5-1.6-7.6-.4z"/><path d="M19.6 5.2c-2.6-1.2-5.2-1.2-7.6.4v14c2.4-1.6 5-1.6 7.6-.4z"/>',
  plot: '<path d="M4 18.6 8.6 12l3.4 3 4.2-7.2"/><circle cx="4" cy="18.6" r="1.6"/><circle cx="8.6" cy="12" r="1.6"/><circle cx="12" cy="15" r="1.6"/><circle cx="16.2" cy="7.8" r="1.6"/><path d="M16.2 4.2h3.8v3.6"/>',
  state: '<path d="M4.4 12a7.6 7.6 0 0 1 12.9-5.5"/><path d="M17.6 12a7.6 7.6 0 0 1-12.9 5.5"/><path d="M17.6 3.6v3.2h-3.2"/><path d="M6.4 20.4v-3.2h3.2"/><circle cx="12" cy="12" r="2.2"/>',
  episodes: '<path d="M4 6.6h16M4 12h16M4 17.4h16"/><path d="M7.6 6.6v0M7.6 12v0M7.6 17.4v0"/>',
  review: '<path d="M12 3.4 19 6v6.2c0 4.4-3 7.3-7 8.8-4-1.5-7-4.4-7-8.8V6z"/><path d="m8.8 11.8 2.2 2.2 4.2-4.4"/>',
  deliver: '<path d="m12 3.4 8 4.2v9L12 20.6 4 16.6v-9z"/><path d="m4 7.6 8 4.2 8-4.2"/><path d="M12 11.8v8.8"/>',
  history: '<circle cx="12" cy="12" r="7.6"/><path d="M12 7.8v4.6l3.2 1.8"/><path d="M4.4 12a7.6 7.6 0 0 1 .7-3.2"/><path d="M4.2 5.2h.6v.6"/>',
  spark: '<path d="M12 3.4 13.8 9l5.6 1.8-5.6 1.8L12 18.2l-1.8-5.6L4.6 10.8 10.2 9z"/><path d="M18.6 16.4v2.8M17.2 17.8h2.8"/>',
  lock: '<rect x="5" y="10.4" width="14" height="10" rx="1.6"/><path d="M8.2 10.4V8a3.8 3.8 0 0 1 7.6 0v2.4"/><circle cx="12" cy="15.2" r="1.4"/>',
  check: '<path d="m5 12.6 4.4 4.4L19 7.4"/>',
  warning: '<path d="M12 3.8 21 19.4H3z"/><path d="M12 9v4.6M12 16.6v.2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  edit: '<path d="M4.6 19.4h3.6l9.4-9.4-3.6-3.6-9.4 9.4z"/><path d="m14.4 4.6 2 2"/>',
  target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.2"/><path d="M12 2.4v2M12 19.6v2M2.4 12h2M19.6 12h2"/>',
  layers: '<path d="m12 3.8 8.2 4-8.2 4-8.2-4z"/><path d="m4 12.2 8 3.8 8-3.8"/><path d="m4 16.4 8 3.8 8-3.8"/>',
  compare: '<rect x="3.4" y="5" width="7" height="14" rx="1.2"/><rect x="13.6" y="5" width="7" height="14" rx="1.2"/><path d="M10 9.4h3.6M11.6 7.8l1.8 1.6-1.8 1.6"/>',
  logout: '<path d="M13.6 4.5H6.2v15h7.4"/><path d="M10.4 12h9.4"/><path d="m16.8 8.9 3.1 3.1-3.1 3.1"/>',
}
