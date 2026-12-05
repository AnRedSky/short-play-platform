/**
 * 分集剧本的推进轨道。
 *
 * 二十集逐集写的时候，人很容易丢进度：这一页只知道自己停在第几集，不知道全剧写完几集、
 * 下一集该写哪一集。这里只做一件事——把「已写 / 未写 / 下一集」算成一条可直接点到集号的轨道。
 */
export interface ScriptTrack {
  /** 全剧集数。 */
  total: number
  /** 已写正文的集号，升序。 */
  written: number[]
  writtenCount: number
  /** 还没写的集数。 */
  missingCount: number
  /** 第一个没写的集号；全部写完为 0。 */
  nextNo: number
  /** 当前集是否已有正文。 */
  currentWritten: boolean
  /** 是否所有集都写完了。 */
  complete: boolean
}

export function scriptTrack(input: { total: number; written: number[]; ep: number }): ScriptTrack {
  const total = Math.max(1, Math.trunc(Number(input.total) || 0))
  const written = [...new Set(input.written.map((no) => Math.trunc(Number(no))).filter((no) => no >= 1 && no <= total))].sort(
    (left, right) => left - right,
  )
  const seen = new Set(written)
  let nextNo = 0
  for (let no = 1; no <= total; no += 1) {
    if (!seen.has(no)) {
      nextNo = no
      break
    }
  }
  return {
    total,
    written,
    writtenCount: written.length,
    missingCount: total - written.length,
    nextNo,
    currentWritten: seen.has(Math.trunc(Number(input.ep) || 0)),
    complete: written.length >= total,
  }
}

/** 「下一待写」这颗按钮的文案：全写完时给结论，已经停在待写集上时说明本集待写。 */
export function scriptTrackNextLabel(track: ScriptTrack, ep: number): string {
  if (track.complete || !track.nextNo) return '全剧已写完'
  if (track.nextNo === Math.trunc(Number(ep) || 0)) return '本集待写'
  return `去第 ${track.nextNo} 集`
}
