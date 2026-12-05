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

/**
 * 审核结论条数：后端审核记录与本机轮次各算各的，页头指标不能再只数后端那份。
 * 本机轮次存在内容仓里（`review.round`），后端记录只统计正式发起过的审核，
 * 两边都不重叠时直接相加；同一集既在本机轮次又在后端记录里出现时仍算两条不同轮次。
 */
export interface ReviewConclusionCount {
  total: number
  passed: number
  returned: number
  fromServer: number
  fromLocal: number
}

const PASSED_WORDS = /通过|交付/
const RETURNED_WORDS = /退回|不通过|返工/

export function countReviewConclusions(
  serverResults: Array<string | null | undefined>,
  localResults: Array<string | null | undefined>,
): ReviewConclusionCount {
  const clean = (rows: Array<string | null | undefined>) =>
    rows.map((text) => String(text ?? '').trim()).filter((text) => text.length > 0)
  const server = clean(serverResults)
  const local = clean(localResults)
  const judged = [...server, ...local]
  const returned = judged.filter((text) => RETURNED_WORDS.test(text)).length
  const passed = judged.filter((text) => !RETURNED_WORDS.test(text) && PASSED_WORDS.test(text)).length
  return {
    total: judged.length,
    passed,
    returned,
    fromServer: server.length,
    fromLocal: local.length,
  }
}
