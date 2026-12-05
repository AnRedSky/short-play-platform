/**
 * 逐集审核进度：二十集里哪几集过了、哪几集退回、哪几集还没审，一眼看清并直接跳过去。
 *
 * 状态优先级：已通过 > 退回待改 > 待审（有正文）> 未写正文。
 * 「下一待审」先找待审，再找退回，都没有就是全剧收口。
 */
export type EpisodeReviewState = 'passed' | 'returned' | 'waiting' | 'blank'

export interface ReviewCell {
  no: number
  state: EpisodeReviewState
}

export interface ReviewTrack {
  cells: ReviewCell[]
  passed: number[]
  returned: number[]
  waiting: number[]
  blank: number[]
  next: number | null
}

export interface ReviewTrackInput {
  total: number
  written: number[]
  passed: number[]
  returned: number[]
}

const STATE_LABEL: Record<EpisodeReviewState, string> = {
  passed: '已通过',
  returned: '退回待改',
  waiting: '待审',
  blank: '未写正文',
}

export function reviewStateLabel(state: EpisodeReviewState): string {
  return STATE_LABEL[state]
}

export function reviewTrack(input: ReviewTrackInput): ReviewTrack {
  const total = Math.max(1, Math.trunc(input.total) || 1)
  const writtenSet = new Set(input.written)
  const passedSet = new Set(input.passed)
  const returnedSet = new Set(input.returned)
  const cells: ReviewCell[] = []
  for (let no = 1; no <= total; no += 1) {
    let state: EpisodeReviewState = 'blank'
    if (passedSet.has(no)) state = 'passed'
    else if (returnedSet.has(no)) state = 'returned'
    else if (writtenSet.has(no)) state = 'waiting'
    cells.push({ no, state })
  }
  const pick = (state: EpisodeReviewState) => cells.filter((cell) => cell.state === state).map((cell) => cell.no)
  const waiting = pick('waiting')
  const returned = pick('returned')
  return {
    cells,
    passed: pick('passed'),
    returned,
    waiting,
    blank: pick('blank'),
    next: waiting[0] ?? returned[0] ?? null,
  }
}

/** 一句话汇总：「已通过 6 集 · 退回 2 集 · 待审 11 集 · 未写 1 集」，全过时改口。 */
export function reviewTrackSummary(track: ReviewTrack): string {
  if (!track.cells.length) return '还没有集可以审核'
  if (track.passed.length === track.cells.length) return `全 ${track.cells.length} 集已全部通过审核`
  const parts = [
    `已通过 ${track.passed.length} 集`,
    `退回 ${track.returned.length} 集`,
    `待审 ${track.waiting.length} 集`,
    `未写 ${track.blank.length} 集`,
  ]
  return parts.join(' · ')
}
