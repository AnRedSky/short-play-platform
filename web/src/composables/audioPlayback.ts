/** 音频试听的纯逻辑：进度换算、时长展示与失败提示，组件只负责挂载与事件。 */

export function clampRatio(currentSeconds: number, durationSeconds: number): number {
  if (!Number.isFinite(durationSeconds) || durationSeconds <= 0) return 0
  if (!Number.isFinite(currentSeconds) || currentSeconds <= 0) return 0
  return Math.min(1, currentSeconds / durationSeconds)
}

export function formatClock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00'
  const total = Math.floor(seconds)
  const minutes = Math.floor(total / 60)
  const rest = total % 60
  return `${minutes}:${String(rest).padStart(2, '0')}`
}

/** 浏览器的媒体错误码翻译成用户能读懂的一句话，页面不再直接抛英文错误。 */
export function describePlaybackError(code: number | null | undefined): string {
  switch (code) {
    case 1:
      return '试听被中断，请重新点击播放'
    case 2:
      return '音频加载失败，文件可能已被回收'
    case 3:
      return '音频解码失败，格式可能不受支持'
    case 4:
      return '音频无法播放，文件缺失或链接已过期'
    default:
      return '音频暂时无法播放，请稍后重试'
  }
}

/** 没有真实文件的条目不给播放入口，避免点了才报错。 */
export function canPreview(mediaId: string | null | undefined): boolean {
  return Boolean(mediaId && mediaId !== '—')
}
