/**
 * 剧本定稿与生产交接：定稿前检查、定稿记录、六类生产需求提取。
 * 全部按锁定剧本与场次正文计算，页面只负责展示与人工补充，不再各自算一套。
 */
import type { Row } from '../../../../services/types.ts'
import type { ContentStore } from '../model'
import { docFromShots, readScriptDoc, type ScriptScene } from './episode-script'
import { isUnfilled, type GapSpot } from './unfilled'

export type NeedKey = '人物' | '场景' | '道具' | '服装' | '声音' | '视觉'

export interface FinalCheck {
  key: string
  label: string
  ok: boolean
  note: string
  /** 未过时去哪处理：集、具体场次或某个工作步骤；已过项不带。 */
  target?: FinalCheckTarget
}

/** 定稿前检查的落点：能直接带回对应页面，不给「自己去找」。 */
export type FinalCheckTarget =
  | { kind: 'episode'; ep: number }
  | { kind: 'scene'; ep: number; scene: string; block?: string }
  | { kind: 'step'; step: 'script' | 'review' | 'story' | 'episode' | 'cast' }

export interface FinalSummary {
  episodes: number
  scenes: number
  blocks: number
  written: number
  reviewed: number
  severe: number
  open: number
  lines: number
}

export interface NeedField {
  key: string
  label: string
  value: string
}

export interface NeedItem {
  id: string
  name: string
  subtitle: string
  /** 人工改写的需求描述，写在 final.need.<id>.desc；为空时用 subtitle。 */
  desc: string
  fields: NeedField[]
  /** 人工补充说明，写在 final.need.<id>.note。 */
  note: string
}

export interface NeedGroup {
  key: NeedKey
  note: string
  items: NeedItem[]
  /** 待补条数：没写地点、没标说话人的正文，不计需求项，但交接前要补齐。 */
  pending?: number
  /** 待补落在哪几场：让「另有 N 场未写地点」可以直接点进去补。 */
  gaps?: GapSpot[]
}

export interface FinalRecord {
  id: string
  at: string
  by: string
  version: string
  episodes: number
  scenes: number
  reviewed: number
  severe: number
  note: string
}

/** 生产交接快照：确认当时六类需求的条目名与数量，下游按这份排期，不随剧本后续改动漂移。 */
export interface HandoffSnapshot {
  at: string
  by: string
  version: string
  groups: Array<{ key: string; note: string; items: string[] }>
}

function text(value: unknown): string {
  return String(value ?? '').trim()
}

function ids(...values: Array<unknown>): string {
  return values.map(text).find(Boolean) ?? ''
}

function clip(value: string, size = 48): string {
  return value.length > size ? `${value.slice(0, size)}…` : value
}

/** 按集读取正文：优先结构化正文，没有正文时按已有分镜搭骨架，和审核、编辑器同一口径。 */
export function readEpisodeScenes(content: ContentStore, ep: number, shots: Row[]): ScriptScene[] {
  const stored = readScriptDoc(content, ep)
  if (stored.scenes.length) return stored.scenes
  return docFromShots(shots.filter((row) => Number(row.ep) === ep))
}

export function missingLabel(list: number[], total: number): string {
  const missing: number[] = []
  for (let no = 1; no <= total; no += 1) if (!list.includes(no)) missing.push(no)
  if (!missing.length) return ''
  return missing.length > 4 ? `缺 E${String(missing[0]).padStart(2, '0')} 等 ${missing.length} 集` : `缺 ${missing.map((no) => `E${String(no).padStart(2, '0')}`).join('、')}`
}

export interface FinalCheckInput {
  written: number[]
  total: number
  scenes: Array<{ ep: number; scene: ScriptScene }>
  severeOpen: number
  storyConfirmed: boolean
  planConfirmed: boolean
  dirty: boolean
  /** 上游改动尚未分析：待分析记录还在，不能只看方案是否确认过。 */
  upstreamPending?: boolean
  /** 每集的场次与内容块条数：本页只载入过部分集，靠它发现「有场次没内容」的空壳集。 */
  episodeStats?: Array<{ no: number; scenes: number; blocks: number }>
}

/** 定稿前六项检查：未完成剧集、空白场次、缺内容场次、严重问题、上游待确认、未保存内容。 */
export function buildFinalChecks(input: FinalCheckInput): FinalCheck[] {
  const total = Math.max(1, input.total)
  const empty = input.scenes.filter((row) => row.scene.blocks.length === 0)
  const blank = input.scenes.filter((row) => row.scene.blocks.length > 0 && !row.scene.blocks.some((block) => text(block.text)))
  const label = (rows: Array<{ ep: number; scene: ScriptScene }>) =>
    rows
      .slice(0, 3)
      .map((row) => `E${String(row.ep).padStart(2, '0')} 第 ${row.scene.no} 场`)
      .join('、')
  // 有场次、没有任何内容块：本页可能没载入那一集，只能从每集统计里看出来。
  const shells = (input.episodeStats ?? []).filter((row) => row.scenes > 0 && row.blocks === 0)
  const shellNote = shells.length
    ? `${shells
        .slice(0, 3)
        .map((row) => `第 ${row.no} 集 ${row.scenes} 个场次没有内容块`)
        .join('；')}${shells.length > 3 ? ` 等 ${shells.length} 集` : ''}`
    : ''
  const missing: number[] = []
  for (let no = 1; no <= total; no += 1) if (!input.written.includes(no)) missing.push(no)
  const upstream = [
    input.storyConfirmed ? '' : '故事方案',
    input.planConfirmed ? '' : '分集规划',
    input.upstreamPending ? '上游修改' : '',
  ].filter(Boolean)
  return [
    {
      key: 'episodes',
      label: '剧集已完成',
      ok: input.written.length >= total,
      note: input.written.length >= total ? `${total}/${total} 集有正文` : `${input.written.length}/${total} 集有正文，${missingLabel(input.written, total)}`,
      target: missing.length ? { kind: 'episode', ep: missing[0] } : undefined,
    },
    {
      key: 'empty-scene',
      label: '场次都有内容块',
      ok: empty.length === 0 && shells.length === 0,
      note: shells.length
        ? `${shellNote}${empty.length ? `；另有 ${empty.length} 个已载入场次没有内容块` : ''}`
        : empty.length
          ? `${empty.length} 个场次没有任何内容块：${label(empty)}`
          : '全部场次都有内容块',
      target: shells.length
        ? { kind: 'episode', ep: shells[0].no }
        : empty.length
          ? { kind: 'scene', ep: empty[0].ep, scene: empty[0].scene.id }
          : undefined,
    },
    {
      key: 'blank-block',
      label: '内容块都写了文字',
      ok: blank.length === 0,
      note: blank.length ? `${blank.length} 个场次内容块为空：${label(blank)}` : '每个内容块都写了内容',
      target: blank.length ? { kind: 'scene', ep: blank[0].ep, scene: blank[0].scene.id } : undefined,
    },
    {
      key: 'severe',
      label: '严重问题已处理',
      ok: input.severeOpen === 0,
      note: input.severeOpen ? `待处理 ${input.severeOpen} 条` : '审核严重问题已清零',
      target: input.severeOpen ? { kind: 'step', step: 'review' } : undefined,
    },
    {
      key: 'upstream',
      label: '上游修改已确认',
      ok: upstream.length === 0,
      note: upstream.length ? `${upstream.join('、')}还有未确认修改` : '故事方案、分集规划与上游影响均已确认',
      target: upstream.length ? { kind: 'step', step: input.upstreamPending ? 'story' : input.storyConfirmed ? 'episode' : 'story' } : undefined,
    },
    {
      key: 'saved',
      label: '内容已保存',
      ok: !input.dirty,
      note: input.dirty ? '还有正文未保存，保存后再定稿' : '工作区内容均已保存',
      target: input.dirty ? { kind: 'step', step: 'script' } : undefined,
    },
  ]
}

/** 全剧概览：集数、场次、内容块、台词与覆盖数，定稿弹窗与页面共用。 */
export function buildFinalSummary(input: {
  episodes: number
  scenes: Array<{ ep: number; scene: ScriptScene }>
  written: number
  reviewed: number
  severe: number
  open: number
}): FinalSummary {
  return {
    episodes: input.episodes,
    scenes: input.scenes.length,
    blocks: input.scenes.reduce((sum, row) => sum + row.scene.blocks.length, 0),
    written: input.written,
    reviewed: input.reviewed,
    severe: input.severe,
    open: input.open,
    lines: input.scenes.reduce((sum, row) => sum + row.scene.blocks.filter((block) => block.type === 'dialogue' && text(block.text)).length, 0),
  }
}

function scenesOf(name: string, scenes: Array<{ ep: number; scene: ScriptScene }>): Array<{ ep: number; scene: ScriptScene }> {
  return scenes.filter((row) => row.scene.chars.some((char) => char === name))
}

function episodeSpan(rows: Array<{ ep: number }>): string {
  if (!rows.length) return '待补'
  const eps = [...new Set(rows.map((row) => row.ep))].sort((left, right) => left - right)
  return eps.length === 1 ? `第 ${eps[0]} 集` : `第 ${eps[0]}–${eps[eps.length - 1]} 集`
}

function needDesc(content: ContentStore, id: string): string {
  return text(content[`final.need.${id}`]?.desc)
}

function needNote(content: ContentStore, id: string): string {
  return text(content[`final.need.${id}`]?.note)
}

function field(key: string, label: string, value: string): NeedField {
  return { key, label, value: text(value) || '待补' }
}

/**
 * 导入时给没写地点、没标说话人的场次自动填的占位名。
 * 这类名字不是真的生产需求：它非空，会让门禁把「什么都没写」判成「已提取」，所以提取时直接跳过、只记缺口。
 * 判据统一放在 `unfilled.ts`，与写作区标记、门禁共用一份。
 */
function realName(value: unknown): string {
  const name = text(value)
  return isUnfilled(name) ? '' : name
}

function sceneSpan(rows: Array<{ ep: number; scene: ScriptScene }>): string {
  const head = rows
    .slice(0, 3)
    .map((row) => `E${String(row.ep).padStart(2, '0')} 第 ${row.scene.no} 场`)
    .join('、')
  return rows.length > 3 ? `${head} 等` : head
}

/** 六类生产需求：人物、场景、道具、服装按锁定正文与档案提取，声音与视觉按场次与镜头提取。 */
export function extractNeedGroups(input: {
  content: ContentStore
  characters: Row[]
  locations: Row[]
  props: Row[]
  shots: Row[]
  scenes: Array<{ ep: number; scene: ScriptScene }>
}): NeedGroup[] {
  // 生产需求只收正文里真正出场的人：人物台账里预留但一场没写的角色，不该让交接永远差两项。
  const people: NeedItem[] = input.characters
    .map((person) => ({ person, rows: scenesOf(text(person.name), input.scenes) }))
    .filter(({ rows }) => rows.length > 0)
    .map(({ person, rows }, index) => {
      const name = text(person.name)
      const patch = input.content[`cast.${text(person.id)}`] ?? {}
      const id = ids(person.id, `cast-${index + 1}`)
      return {
        id: `人物-${id}`,
        name: name || `人物 ${index + 1}`,
        subtitle: ids(patch.identity, patch.role, '身份待补'),
        fields: [
          field('identity', '人物身份', text(patch.identity) || text(patch.role) || text(person.role)),
          field(
            'setting',
            '基础设定',
            [(text(patch.age) || text(person.age)) && `${text(patch.age) || text(person.age)} 岁`, text(patch.build) || text(person.build)]
              .filter(Boolean)
              .join(' · '),
          ),
          field('look', '外形描述', text(patch.look) || text(person.look)),
          field('personality', '性格特征', text(patch.personality)),
          field('episodes', '出场剧集', episodeSpan(rows)),
          field('scenes', '出场场次', rows.length ? `${rows.length} 场（${rows.slice(0, 3).map((row) => `E${String(row.ep).padStart(2, '0')} 第 ${row.scene.no} 场`).join('、')}）` : '待补'),
          field('arc', '剧情变化', text(patch.arc) || text(patch.growth)),
          field('costume', '服装变化', text(patch.costume) || text(person.costume)),
          field('state', '状态变化', text(patch.state)),
        ],
        desc: needDesc(input.content, `人物-${id}`),
        note: needNote(input.content, `人物-${id}`),
      }
    })

  const unplaced = input.scenes.filter((row) => !realName(row.scene.location))
  const locationNames = [...new Set(input.scenes.map((row) => realName(row.scene.location)).filter(Boolean))]
  const scenesNeeds: NeedItem[] = locationNames.map((name, index) => {
    const rows = input.scenes.filter((row) => row.scene.location === name)
    const row = input.locations.find((item) => text(item.name) === name) ?? {}
    const id = ids(row.id, `location-${index + 1}`)
    const times = [...new Set(rows.map((item) => text(item.scene.time)).filter(Boolean))]
    const spaces = [...new Set(rows.map((item) => text(item.scene.space)).filter(Boolean))]
    return {
      id: `场景-${id}`,
      name,
      subtitle: [spaces.join(' / '), times.join(' / ')].filter(Boolean).join(' · ') || '类型待补',
      fields: [
        field('desc', '场景描述', text(row.layout) || text(row.desc)),
        field('type', '场景类型', spaces.join(' / ')),
        field('positions', '出现位置', rows.length ? `${rows.length} 场（${rows.slice(0, 3).map((item) => `E${String(item.ep).padStart(2, '0')} 第 ${item.scene.no} 场`).join('、')}）` : '待补'),
        field('time', '时间条件', times.join(' / ')),
        field('state', '状态变化', text(row.light) || text(row.state)),
      ],
      desc: needDesc(input.content, `场景-${id}`),
      note: needNote(input.content, `场景-${id}`),
    }
  })

  const propNeeds: NeedItem[] = []
  const costumeNeeds: NeedItem[] = []
  input.props.forEach((prop, index) => {
    const name = text(prop.name) || `道具 ${index + 1}`
    const id = ids(prop.id, `prop-${index + 1}`)
    const kind = text(prop.type)
    const item: NeedItem = {
      id: `${/服装/.test(kind) ? '服装' : '道具'}-${id}`,
      name,
      subtitle: [kind, text(prop.owner)].filter(Boolean).join(' · ') || '属性待补',
      fields: [
        field('look', '属性描述', text(prop.look)),
        field('user', '使用人物', text(prop.owner)),
        field('scenes', '使用场次', typeof prop.refs === 'number' ? `${prop.refs} 处出场` : text(prop.refs)),
        field('purpose', '使用目的', text(prop.purpose) || (/服装/.test(kind) ? '人物服装，保证同场次内一致' : '推动剧情的关键物件，需保证外观连续')),
        field('state', '状态变化', text(prop.state)),
        field('importance', '剧情重要性', text(prop.consistency) || (kind === '关键道具' ? '关键道具，需保证外观一致' : '待补')),
      ],
      desc: needDesc(input.content, `${/服装/.test(kind) ? '服装' : '道具'}-${id}`),
      note: needNote(input.content, `${/服装/.test(kind) ? '服装' : '道具'}-${id}`),
    }
    if (/服装/.test(kind)) costumeNeeds.push(item)
    else propNeeds.push(item)
  })

  const voices: NeedItem[] = []
  const speakerLines = new Map<string, number>()
  const voiceGaps: GapSpot[] = []
  let unlabelledLines = 0
  for (const row of input.scenes) {
    for (const block of row.scene.blocks) {
      if (block.type !== 'dialogue' || !text(block.text)) continue
      const speaker = realName(block.speaker)
      if (!speaker) {
        unlabelledLines += 1
        voiceGaps.push({ ep: row.ep, sceneId: row.scene.id, no: row.scene.no, blockId: block.id, label: '未标说话人' })
        continue
      }
      speakerLines.set(speaker, (speakerLines.get(speaker) ?? 0) + 1)
    }
  }
  for (const [speaker, count] of speakerLines) {
    voices.push({
      id: `声音-${speaker}`,
      name: `${speaker} 对白`,
      subtitle: `${count} 段台词`,
      fields: [
        field('kind', '声音类型', '人物对白'),
        field('scene', '出现场次', `${count} 段`),
        field('purpose', '使用目的', '交代剧情与人物关系'),
        field('state', '状态变化', '待补'),
      ],
      desc: needDesc(input.content, `声音-${speaker}`),
      note: needNote(input.content, `声音-${speaker}`),
    })
  }
  const ambience = [...new Set(input.shots.map((shot) => text(shot.ambience)).filter(Boolean))]
  ambience.slice(0, 6).forEach((line, index) => {
    voices.push({
      id: `声音-环境-${index + 1}`,
      name: clip(line, 24),
      subtitle: '环境声 / 音效',
      fields: [
        field('kind', '声音类型', '环境声'),
        field('scene', '出现场次', '按分镜落点'),
        field('purpose', '使用目的', '建立空间与情绪'),
        field('state', '状态变化', '待补'),
      ],
      desc: needDesc(input.content, `声音-环境-${index + 1}`),
      note: needNote(input.content, `声音-环境-${index + 1}`),
    })
  })

  const visuals: NeedItem[] = [...new Set(input.shots.map((shot) => text(shot.vfx)).filter(Boolean))]
    .slice(0, 6)
    .map((line, index) => ({
      id: `视觉-${index + 1}`,
      name: clip(line, 24),
      subtitle: '特殊视觉效果',
      fields: [
        field('kind', '视觉类型', '特殊效果'),
        field('scene', '出现场次', '按分镜落点'),
        field('purpose', '使用目的', '强化关键动作或氛围'),
        field('state', '状态变化', '待补'),
      ],
      desc: needDesc(input.content, `视觉-${index + 1}`),
      note: needNote(input.content, `视觉-${index + 1}`),
    }))

  return [
    { key: '人物', note: '身份、外形、性格与出场变化，逐人可编辑补充', items: people },
    {
      key: '场景',
      note: unplaced.length
        ? `按锁定正文去重，含类型、位置与时间条件；另有 ${unplaced.length} 场未写地点（${sceneSpan(unplaced)}），需补地点后再交下游`
        : '按锁定正文去重，含类型、位置与时间条件',
      items: scenesNeeds,
      pending: unplaced.length,
      gaps: unplaced.map((row) => ({ ep: row.ep, sceneId: row.scene.id, no: row.scene.no, label: '地点未写' })),
    },
    { key: '道具', note: '按道具档案提取，标明使用人物与状态变化', items: propNeeds },
    { key: '服装', note: '服装类道具单列，保证同一场次内一致', items: costumeNeeds },
    {
      key: '声音',
      note: unlabelledLines
        ? `对白与音效分开列，便于配音排期；另有 ${unlabelledLines} 段对白未标说话人，需补后再排配音`
        : '对白与音效分开列，便于配音排期',
      items: voices,
      pending: unlabelledLines,
      gaps: voiceGaps,
    },
    { key: '视觉', note: '特殊画面与一致性要求', items: visuals },
  ]
}

/** 需求缺口：字段仍是“待补”或整类为空都算缺，交接前必须补齐；pending 是没写地点/没标说话人的待补条数。 */
export function needGaps(groups: NeedGroup[]): Array<{ key: NeedKey; empty: boolean; missing: number; pending: number }> {
  return groups.map((group) => ({
    key: group.key,
    empty: group.items.length === 0,
    missing: group.items.reduce((sum, item) => sum + item.fields.filter((row) => row.value === '待补' || !row.value).length, 0),
    pending: group.pending ?? 0,
  }))
}

export function readFinalRecords(content: ContentStore): FinalRecord[] {
  const raw = text(content['final.record']?.items)
  if (!raw) return []
  try {
    const parsed = JSON.parse(raw) as unknown
    if (!Array.isArray(parsed)) return []
    return (parsed as FinalRecord[])
      .filter((row) => row && typeof row === 'object' && text(row.at))
      .sort((left, right) => String(right.at).localeCompare(String(left.at)))
  } catch {
    return []
  }
}

export function buildFinalRecord(input: {
  version: string
  by: string
  at: string
  summary: FinalSummary
  note: string
}): FinalRecord {
  return {
    id: `FD-${Date.now().toString(36)}`,
    at: input.at,
    by: input.by,
    version: input.version || '未建立版本',
    episodes: input.summary.episodes,
    scenes: input.summary.scenes,
    reviewed: input.summary.reviewed,
    severe: input.summary.severe,
    note: input.note,
  }
}

/** 定稿后的改动登记：有记录就说明当前正文已经不是定稿版本，需要重新定稿并生成新版本。 */
export function readFinalDrift(content: ContentStore): { at: string; ep: string } {
  const row = content['final.drift'] ?? {}
  return { at: text(row.at), ep: text(row.ep) }
}

/** 交接时留快照：条目名按序存下来，下游按这份单子排期，本页据此判是否过期。 */
export function buildHandoffSnapshot(input: {
  at: string
  by: string
  version: string
  groups: NeedGroup[]
}): HandoffSnapshot {
  return {
    at: input.at,
    by: input.by,
    version: text(input.version) || '未建立版本',
    groups: input.groups.map((row) => ({ key: row.key, note: row.note, items: row.items.map((item) => item.name) })),
  }
}

/** 读交接快照；老记录只存了时间与计数，没有明细，按「无快照」处理。明细以 JSON 字符串存在 final.handoff.groups。 */
export function readHandoffSnapshot(content: ContentStore): HandoffSnapshot | null {
  const row = content['final.handoff']
  if (!row) return null
  const raw = text(row.groups)
  if (!raw) return null
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return null
  }
  if (!Array.isArray(parsed)) return null
  const groups = parsed.map((group: { key?: unknown; note?: unknown; items?: unknown }) => ({
    key: text(group?.key),
    note: text(group?.note),
    items: Array.isArray(group?.items) ? group.items.map(text) : [],
  }))
  return { at: text(row.confirmed), by: text(row.by), version: text(row.version), groups }
}

/** 交接后需求变没变：比条目名、比各类条数、比剧本版本，任一处不同就要重新确认。 */
export function handoffDrift(
  snapshot: HandoffSnapshot | null,
  groups: NeedGroup[],
  version: string,
): { changed: boolean; reasons: string[] } {
  if (!snapshot) return { changed: false, reasons: [] }
  const reasons: string[] = []
  if (snapshot.version && text(version) && snapshot.version !== text(version)) {
    reasons.push(`剧本版本 ${snapshot.version} → ${text(version)}`)
  }
  const current = groups.map((row) => ({ key: row.key, items: row.items.map((item) => item.name) }))
  for (const group of current) {
    const before = snapshot.groups.find((row) => row.key === group.key)
    if (!before) {
      reasons.push(`新增${group.key}需求`)
      continue
    }
    const added = group.items.filter((name) => !before.items.includes(name))
    const removed = before.items.filter((name) => !group.items.includes(name))
    if (added.length) reasons.push(`${group.key}新增 ${added.length} 项（${added.slice(0, 3).join('、')}）`)
    if (removed.length) reasons.push(`${group.key}减少 ${removed.length} 项（${removed.slice(0, 3).join('、')}）`)
  }
  for (const before of snapshot.groups) {
    if (!current.some((row) => row.key === before.key)) reasons.push(`${before.key}需求整类消失`)
  }
  return { changed: reasons.length > 0, reasons }
}

