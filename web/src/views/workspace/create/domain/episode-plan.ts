/**
 * 分集规划领域逻辑：把全剧结构、单集大纲、候选、拆并集与确认状态收敛为同一份本地规划。
 * 规划层只调整集序与大纲，不改写已生产场次；场次按来源集绑定，确认后才允许进入分集剧本。
 */
import type { ContentStore } from '../model'
import type { StoryPlan } from './contracts'
import type { GateCheck, GateResult } from './gates'

export interface EpisodePlanItem {
  no: number
  sourceNos: number[]
  stage: string
  title: string
  goal: string
  conflict: string
  events: string
  characters: string
  development: string
  result: string
  hook: string
  status: string
}

export interface EpisodePlanCandidate {
  generatedAt: string
  range: string
  source: string
  items: EpisodePlanItem[]
}

export interface PlanChangePreview {
  title: string
  original: string[]
  next: string[]
  affected: string[]
  regenerate: string[]
}

export interface EpisodePlanGateInput {
  items: EpisodePlanItem[]
  targetCount: number
  /** 故事方案还缺哪几项，由故事门禁同一份口径算出，本门禁不再自己拼兜底。 */
  storyMissing: string[]
}

interface StageBand {
  key: string
  label: string
  from: number
  to: number
}

const STORY_BANDS: StageBand[] = [
  { key: 'open', label: '故事开端', from: 0, to: 0.14 },
  { key: 'conflict', label: '主要矛盾形成', from: 0.14, to: 0.29 },
  { key: 'relation', label: '人物关系发展', from: 0.29, to: 0.43 },
  { key: 'escalate', label: '剧情冲突升级', from: 0.43, to: 0.58 },
  { key: 'turn', label: '中段关键转折', from: 0.58, to: 0.71 },
  { key: 'climax', label: '故事高潮', from: 0.71, to: 0.86 },
  { key: 'ending', label: '最终结局', from: 0.86, to: 1 },
]

const EPISODE_FIELDS: Array<{ key: keyof EpisodePlanItem; label: string }> = [
  { key: 'title', label: '集名' },
  { key: 'goal', label: '剧情目标' },
  { key: 'conflict', label: '核心冲突' },
  { key: 'events', label: '关键事件' },
  { key: 'characters', label: '主要人物' },
  { key: 'development', label: '人物发展' },
  { key: 'result', label: '剧情推进结果' },
  { key: 'hook', label: '结尾悬念' },
]

function text(value: unknown): string {
  return String(value ?? '').trim()
}

function jsonRows(raw: unknown): Record<string, unknown>[] {
  const value = text(raw)
  if (!value) return []
  try {
    const parsed = JSON.parse(value) as unknown
    return Array.isArray(parsed)
      ? parsed.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === 'object')
      : []
  } catch {
    return []
  }
}

function sourceList(value: unknown, fallback: number): number[] {
  if (Array.isArray(value)) {
    return [...new Set(value.map(Number).filter((no) => no >= 1))]
  }
  return fallback >= 1 ? [fallback] : []
}

/** 阶段按集次在**全剧目标集数**中的位置算：按当前已排集数算会把前几集误判成中后段。 */
export function stageFor(no: number, total: number): StageBand {
  const at = total <= 1 ? 0 : (no - 1) / (total - 1)
  return STORY_BANDS.find((band) => at <= band.to || band.to === 1) ?? STORY_BANDS[0]
}

/**
 * 阶段名是否落在七段标准名里。
 *
 * 结构覆盖原来只数「有几个不同的阶段名」，手写一个「矛盾升级」也照样算一段，
 * 阶段反而比写标准名更容易凑齐。带编号前缀（「04 剧情冲突升级」）仍认作标准。
 */
export function isStandardStage(label: unknown): boolean {
  const value = text(label)
  if (!value) return false
  return STORY_BANDS.some((band) => value.includes(band.label))
}

function cleanItem(row: Record<string, unknown>, fallbackNo: number, total: number): EpisodePlanItem {
  const no = Number(row.no) || fallbackNo
  return {
    no,
    sourceNos: sourceList(row.sourceNos, Number(row.sourceNo) || no),
    stage: text(row.stage) || stageFor(no, total).label,
    title: text(row.title),
    goal: text(row.goal),
    conflict: text(row.conflict),
    events: text(row.events),
    characters: text(row.characters),
    development: text(row.development),
    result: text(row.result ?? row.outcome),
    hook: text(row.hook),
    status: text(row.status),
  }
}

/** 读取当前规划；没有规划时按项目剧集骨架与本地补充字段即时建立默认规划。 */
export function readEpisodeBoard(content: ContentStore, episodes: Record<string, unknown>[], total = 0): EpisodePlanItem[] {
  const stored = jsonRows(content['episode.board']?.items)
  if (stored.length) {
    return stored
      .map((row, index) => cleanItem(row, index + 1, stored.length))
      .sort((left, right) => left.no - right.no)
      .map((row, index) => ({ ...row, no: index + 1 }))
  }
  const virtualTarget = Math.max(
    Number(String(content.story?.targetEpisodes ?? '').replace(/[^\d]/g, '')) || 0,
    Number(String(content['episode.board']?.targetCount ?? '').replace(/[^\d]/g, '')) || 0,
  )
  const count = Math.max(total, episodes.length, virtualTarget)
  return Array.from({ length: count }, (_, index) => {
    const no = index + 1
    const row = episodes.find((item) => Number(item.no) === no) ?? {}
    const local = content[`episode.${no}`] ?? {}
    const confirmed = text(content[`episode.confirm.${no}`]?.confirmed)
    return cleanItem(
      {
        ...row,
        ...local,
        no,
        sourceNos: [no],
        stage: local.stage ?? stageFor(no, count).label,
        result: local.result ?? local.outcome ?? row.result ?? row.outcome ?? '',
        status: local.status ?? row.status ?? (confirmed ? '已确认' : '待规划'),
      },
      no,
      count,
    )
  })
}

export function readEpisodeCandidate(content: ContentStore): EpisodePlanCandidate | null {
  const raw = content['episode.candidate']
  if (!raw?.items) return null
  const items = jsonRows(raw.items)
  if (!items.length) return null
  return {
    generatedAt: text(raw.generatedAt),
    range: text(raw.range) || '全剧',
    source: text(raw.source) || '智能规划',
    items: items
      .map((row, index) => cleanItem(row, index + 1, items.length))
      .sort((left, right) => left.no - right.no)
      .map((row, index) => ({ ...row, no: index + 1 })),
  }
}

/** 没有单集字段时按故事阶段补足；候选生成不直接覆盖已应用规划。 */
export function generateEpisodePlan(input: {
  total: number
  story: StoryPlan
  titles: string[]
  characters: string[]
  seeds?: EpisodePlanItem[]
}): EpisodePlanItem[] {
  const total = Math.max(1, Math.round(input.total))
  const leads = input.characters.slice(0, 3)
  const lead = leads[0] || '主角'
  const rival = leads[1] || '对手'
  const third = leads[2] || '关键配角'
  const beats = [
    (title: string) => `${lead}从「${title}」留下的线索切入，第一次把${rival}的隐瞒摆到台面。`,
    (title: string) => `${lead}围绕「${title}」分头查证，${third}给出的旧物证让时间线出现断点。`,
    (title: string) => `「${title}」把${lead}与${rival}逼进同一场对峙，双方对同一证据给出相反解释。`,
    (title: string) => `${lead}追查「${title}」中的地址，发现${rival}早在二十年前就参与其中。`,
    (title: string) => `${third}交出「${title}」的关键材料，${lead}必须在公开与保护之间选择。`,
    (title: string) => `${lead}借「${title}」重建当晚经过，却发现自己记住的版本也有缺口。`,
    (title: string) => `「${title}」让${rival}主动让步，代价是${lead}必须放弃一条已经验证的线索。`,
  ]
  const conflicts: Record<string, string> = {
    open: `${lead}想确认线索真伪，${rival}不愿再翻旧事`,
    conflict: `${lead}主张公开证据，${rival}坚持先查清来源`,
    relation: `继续合作，还是各自保留最后一张底牌`,
    escalate: `立场被公开后，双方都无法体面退场`,
    turn: `旧证据指向自己人，${lead}必须重新判断敌友`,
    climax: `真相与关系只能保住一个`,
    ending: `谁来承担已经无法撤回的后果`,
  }
  return Array.from({ length: total }, (_, index) => {
    const no = index + 1
    const band = stageFor(no, total)
    const seed = input.seeds?.find((row) => row.no === no)
    const title = seed?.title || input.titles[index] || stageTitle(band, no)
    const goal = seed?.goal || `第 ${no} 集《${title}》：${beats[index % beats.length](title)}`
    const events = seed?.events || `${no}.1 ${lead}根据「${title}」找到${third}，拿到一件与口供矛盾的新物证。\n${no}.2 ${rival}抢先解释物证来源，双方第一次当面对质。`
    const development = seed?.development || (band.key === 'ending' ? `${lead}与${rival}各自承担代价，关系重新划线。` : `${lead}对${rival}的信任从${band.key === 'open' ? '试探' : '依赖'}转为${band.key === 'climax' ? '对峙' : '怀疑'}。`)
    const result = seed?.result || `${band.label}完成：${title}的线索被确认一半，但${rival}仍有未交出的部分。`
    const hook = seed?.hook || (band.key === 'ending' ? `最后一个镜头回扣「${title}」，留下未说完的一句话。` : `结尾抛出反证：${rival}手里还有一份${third}不知道的材料。`)
    return {
      no,
      sourceNos: seed?.sourceNos ?? [no],
      stage: band.label,
      title,
      goal,
      conflict: seed?.conflict || conflicts[band.key] || `${lead}与${rival}对真相的解释相反`,
      events,
      characters: seed?.characters || [lead, rival, third].filter(Boolean).join('、'),
      development,
      result,
      hook,
      status: seed?.status || '待确认',
    }
  })
}

function stageTitle(band: StageBand, no: number): string {
  const tails: Record<string, string> = {
    open: '雨夜的第一封信',
    conflict: '对不上的门牌',
    relation: '同一条旧路',
    escalate: '公开的裂痕',
    turn: '被换掉的证据',
    climax: '所有人的选择',
    ending: '迟到的那封信',
  }
  return `${tails[band.key] ?? '未命名'} · ${String(no).padStart(2, '0')}`
}

export function changePreview(items: EpisodePlanItem[], targetCount: number, singleSeconds: number): PlanChangePreview {
  const total = Math.max(1, Math.round(targetCount))
  const gap = total - items.length
  const next = resizeEpisodePlan(items, total).items
  const average = total ? Math.round(singleSeconds * items.length / total) : singleSeconds
  return {
    title: `目标集数 ${items.length} → ${total}`,
    original: [`当前 ${items.length} 集，单集约 ${singleSeconds} 秒`, `剧情容量按 ${items.length} 集分配`],
    next: [`调整后 ${total} 集，单集目标约 ${average} 秒`, gap > 0 ? `新增 ${gap} 集承载中后段剧情` : gap < 0 ? `压缩 ${Math.abs(gap)} 集，需合并相邻悬念` : '集数不变'],
    affected: gap > 0 ? ['末段剧情容量被摊薄', '新增集需要重新分配关键事件', '原结局集顺延'] : ['相邻集关键事件密度上升', '结尾悬念需要重新排布', '原结局集前移'],
    regenerate: gap > 0 ? [`第 ${items.length + 1}–${total} 集大纲`, '结局集与回扣镜头'] : ['被压缩区间的相邻集大纲', '结局集与回扣镜头'],
  }
}

export function resizeEpisodePlan(items: EpisodePlanItem[], targetCount: number): { items: EpisodePlanItem[]; added: number; removed: number } {
  const total = Math.max(1, Math.round(targetCount))
  if (total === items.length) return { items: items.map((row, index) => ({ ...row, no: index + 1 })), added: 0, removed: 0 }
  if (total < items.length) {
    const kept = items.slice(0, total)
    return {
      items: kept.map((row, index) => ({ ...row, no: index + 1 })),
      added: 0,
      removed: items.length - total,
    }
  }
  const last = items.at(-1)
  const addedRows = Array.from({ length: total - items.length }, (_, index) => {
    const no = items.length + index + 1
    const band = stageFor(no, total)
    return {
      no,
      sourceNos: [],
      stage: band.label,
      title: `待规划 · ${String(no).padStart(2, '0')}`,
      goal: `补充「${band.label}」阶段剧情，承接第 ${no - 1} 集的结果。`,
      conflict: last?.conflict || '待补核心冲突',
      events: `新增第 ${no} 集关键事件，需与前后集重新对齐。`,
      characters: last?.characters || '',
      development: '待补人物发展',
      result: '待补剧情推进结果',
      hook: last?.hook || '待补结尾悬念',
      status: '待规划',
    } satisfies EpisodePlanItem
  })
  return {
    items: [...items, ...addedRows].map((row, index) => ({ ...row, no: index + 1 })),
    added: total - items.length,
    removed: 0,
  }
}

/** 拆集只新增规划位，不复制来源场次；新集需要单独补大纲与正文。 */
export function splitPlan(items: EpisodePlanItem[], index: number): { items: EpisodePlanItem[]; preview: PlanChangePreview } {
  const current = items[index]
  if (!current) return { items: items.map((row, index) => ({ ...row, no: index + 1 })), preview: emptyPreview('拆分本集') }
  const upper: EpisodePlanItem = {
    ...current,
    no: current.no,
    title: `${current.title || `第 ${current.no} 集`}（上）`,
    goal: splitGoal(current.goal, true),
    events: splitEvents(current.events, true),
    result: '上集停在关键证据被拿到、但尚未公开的节点。',
    hook: '中段悬念：证据被第三方看见，立场开始动摇。',
    status: '待确认',
  }
  const lower: EpisodePlanItem = {
    ...current,
    no: current.no + 1,
    sourceNos: [],
    title: `${current.title || `第 ${current.no} 集`}（下）`,
    goal: splitGoal(current.goal, false),
    events: splitEvents(current.events, false),
    result: current.result,
    hook: current.hook,
    status: '待规划',
  }
  const next = [...items.slice(0, index), upper, lower, ...items.slice(index + 1)].map((row, at) => ({ ...row, no: at + 1 }))
  return {
    items: next,
    preview: {
      title: `拆分第 ${current.no} 集：${items.length} → ${next.length} 集`,
      original: [`第 ${current.no} 集《${current.title}》：${current.goal || '剧情目标待补'}`, `结尾悬念：${current.hook || '未写'}`],
      next: [`第 ${current.no} 集《${upper.title}》：${upper.goal}`, `第 ${current.no + 1} 集《${lower.title}》：${lower.goal}`],
      affected: [
        `原第 ${current.no + 1} 集起顺延为第 ${current.no + 2} 集起`,
        '前后集钩子需要重新对齐',
        `审核范围扩展为 ${next.length} 集`,
      ],
      regenerate: [`第 ${current.no}–${Math.min(current.no + 1, next.length)} 集大纲`, '相邻两集的集尾悬念'],
    },
  }
}

/** 并集把两集大纲合成一条，来源场次取并集，集号与后续规划同步前移。 */
export function mergePlan(items: EpisodePlanItem[], index: number): { items: EpisodePlanItem[]; preview: PlanChangePreview } {
  const current = items[index]
  const nextRow = items[index + 1]
  if (!current || !nextRow) return { items: items.map((row, no) => ({ ...row, no: no + 1 })), preview: emptyPreview('合并相邻两集') }
  const merged: EpisodePlanItem = {
    ...current,
    sourceNos: [...new Set([...current.sourceNos, ...nextRow.sourceNos])],
    title: `${current.title || `第 ${current.no} 集`}（合并）`,
    goal: [current.goal, nextRow.goal].filter(Boolean).join('；'),
    conflict: [current.conflict, nextRow.conflict].filter(Boolean).join('；'),
    events: [current.events, nextRow.events].filter(Boolean).join('\n'),
    characters: [...new Set([current.characters, nextRow.characters].join('、').split('、').filter(Boolean))].join('、'),
    development: nextRow.development || current.development,
    result: nextRow.result || current.result,
    hook: nextRow.hook || current.hook,
    status: '待确认',
  }
  const result = [...items.slice(0, index), merged, ...items.slice(index + 2)].map((row, at) => ({ ...row, no: at + 1 }))
  return {
    items: result,
    preview: {
      title: `合并第 ${current.no}、${nextRow.no} 集：${items.length} → ${result.length} 集`,
      original: [`第 ${current.no} 集《${current.title}》：${current.goal || '待补'}`, `第 ${nextRow.no} 集《${nextRow.title}》：${nextRow.goal || '待补'}`],
      next: [`第 ${current.no} 集《${merged.title}》：${merged.goal}`],
      affected: [
        `原第 ${nextRow.no + 1} 集起前移为第 ${nextRow.no} 集起`,
        '来源场次合并绑定到同一集',
        `审核范围收缩为 ${result.length} 集`,
      ],
      regenerate: [`第 ${current.no} 集大纲`, '合并处的节奏与集尾悬念'],
    },
  }
}

function splitGoal(goal: string, upper: boolean): string {
  const parts = goal.split(/[；;]|。|\n/).map((row) => row.trim()).filter(Boolean)
  if (parts.length >= 2) return upper ? parts.slice(0, Math.ceil(parts.length / 2)).join('；') : parts.slice(Math.ceil(parts.length / 2)).join('；')
  return upper ? `${goal || '本集目标'}；先完成证据发现与第一次对峙。` : `${goal || '本集目标'}；再完成证据公开与关系反转。`
}

function splitEvents(events: string, upper: boolean): string {
  const parts = events.split(/\n|；|;/).map((row) => row.trim()).filter(Boolean)
  if (parts.length >= 2) return (upper ? parts.slice(0, Math.ceil(parts.length / 2)) : parts.slice(Math.ceil(parts.length / 2))).join('\n')
  return upper ? `${events || '关键事件'}；前半段停在证据被拿到。` : `${events || '关键事件'}；后半段完成公开对峙。`
}

function emptyPreview(title: string): PlanChangePreview {
  return { title, original: [], next: [], affected: [], regenerate: [] }
}

/** 调整顺序后重新编号；正文与场次仍按来源集绑定，不随展示集号漂移。 */
export function reorderPlan(items: EpisodePlanItem[], from: number, to: number): EpisodePlanItem[] {
  if (from === to || from < 0 || to < 0 || from >= items.length || to >= items.length) return items.map((row, index) => ({ ...row, no: index + 1 }))
  const next = [...items]
  const [row] = next.splice(from, 1)
  next.splice(to, 0, row)
  return next.map((item, index) => ({ ...item, no: index + 1 }))
}

export function timelineConflicts(items: EpisodePlanItem[]): string[] {
  const index = new Map(items.map((row, at) => [row.no, at]))
  const conflicts: string[] = []
  items.forEach((row, at) => {
    const refs = `${row.events}\n${row.development}`.match(/第\s*(\d+)\s*集/g) ?? []
    for (const ref of refs) {
      const no = Number(ref.replace(/\D/g, ''))
      const target = index.get(no)
      if (target != undefined && target > at + 1 && /承接|延续|回扣|后果/.test(`${row.events}\n${row.development}`)) {
        conflicts.push(`第 ${row.no} 集提前依赖第 ${no} 集的结果`)
      }
    }
  })
  return [...new Set(conflicts)].slice(0, 6)
}

/** 单集字段、全剧阶段、目标集数与时间线四项齐备，才允许确认分集规划。 */
export function checkEpisodePlanGate(input: EpisodePlanGateInput): GateResult {
  const missing = input.items
    .map((row) => ({
      no: row.no,
      gaps: EPISODE_FIELDS.filter((field) => !String(row[field.key] ?? '').trim()).map((field) => field.label),
    }))
    .filter((entry) => entry.gaps.length)
  // 与六区同一口径：手写成七段之外的名字不算一个阶段，否则确认会被这些自定义名放过去。
  const stages = new Set(input.items.map((row) => row.stage).filter(isStandardStage))
  const stageGoal = Math.min(5, input.items.length)
  const offStage = input.items.filter((row) => !isStandardStage(row.stage)).map((row) => row.no)
  const hasEnding = [...stages].some((stage) => stage.includes('最终结局'))
  const conflicts = timelineConflicts(input.items)
  const fieldNote = missing.length
    ? [
        missing
          .slice(0, 3)
          .map((entry) => `第 ${entry.no} 集缺${entry.gaps.join('、')}`)
          .join('；'),
        missing.length > 3 ? `等 ${missing.length} 集` : '',
      ]
        .filter(Boolean)
        .join('；')
    : '八项单集字段已齐备'
  const checks: GateCheck[] = [
    {
      key: 'story',
      label: '故事方案就绪',
      ok: input.storyMissing.length === 0,
      note: input.storyMissing.length ? `缺少${input.storyMissing.join('、')}` : '七项故事字段已齐备',
    },
    {
      key: 'total',
      label: '总集数明确',
      ok: input.items.length > 0 && input.items.length === Math.max(1, Math.round(input.targetCount)),
      note: `${input.items.length} 集规划 / 目标 ${Math.max(1, Math.round(input.targetCount))} 集`,
    },
    {
      key: 'fields',
      label: '单集字段完整',
      ok: missing.length === 0,
      note: fieldNote,
    },
    {
      key: 'structure',
      label: '全剧结构覆盖',
      ok: stages.size >= stageGoal && hasEnding,
      note: [
        `${stages.size} 个阶段`,
        hasEnding ? '结局已安排' : '结局阶段待补',
        offStage.length ? `第 ${offStage.slice(0, 3).join('、')} 集阶段名不在七段内` : '',
      ]
        .filter(Boolean)
        .join('，'),
    },
    {
      key: 'timeline',
      label: '时间线无冲突',
      ok: conflicts.length === 0,
      note: conflicts.length ? conflicts.join('；') : '相邻集与跨集引用未发现倒序依赖',
    },
  ]
  const blockers = checks.filter((check) => !check.ok).map((check) => `${check.label}：${check.note}`)
  return { ok: blockers.length === 0, checks, blockers }
}

/** 集纲进度：排到哪一集、字段齐不齐，决定「接着排下一段」从第几集起。 */
export interface EpisodePlanProgress {
  total: number
  drafted: number
  complete: number
  missingNos: number[]
  gaps: Array<{ label: string; count: number }>
}

export function episodePlanProgress(items: EpisodePlanItem[], targetCount: number): EpisodePlanProgress {
  const total = Math.max(items.length, Math.max(1, Math.round(targetCount)))
  const draftedRows = items.filter((row) => String(row.goal ?? '').trim())
  const completeRows = items.filter((row) => EPISODE_FIELDS.every((field) => String(row[field.key] ?? '').trim()))
  const draftedNos = new Set(draftedRows.map((row) => row.no))
  const missingNos = Array.from({ length: total }, (_, index) => index + 1).filter((no) => !draftedNos.has(no))
  const gaps = EPISODE_FIELDS.map((field) => ({
    label: field.label,
    count: items.filter((row) => !String(row[field.key] ?? '').trim()).length,
  })).filter((row) => row.count > 0)
  return { total, drafted: draftedRows.length, complete: completeRows.length, missingNos, gaps }
}
