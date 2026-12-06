/**
 * 剧本工作台的领域契约：把页面里的本地内容收敛为故事、剧集、剧本正文与生产需求四类结构。
 * 当前仍以本地内容为数据源，后续接入正式接口时只需替换读取适配器。
 */
import type { ContentStore } from '../model'

export type ScriptBlockType =
  | 'action'
  | 'dialogue'
  | 'behavior'
  | 'narration'
  | 'context'
  | 'transition'

export interface StoryPlan {
  oneLine: string
  synopsis: string
  theme: string
  background: string
  mainline: string
  conflict: string
  ending: string
  relations: string
}

export interface StoryRelation {
  id: string
  from: string
  to: string
  type: string
  startEp: string
  change: string
}

export interface EpisodePlan {
  no: number
  title: string
  goal: string
  conflict: string
  events: string
  characters: string
  development: string
  result: string
  hook: string
  confirmed: boolean
}

export interface ScriptBlock {
  id: string
  type: ScriptBlockType
  speaker: string
  text: string
  tone?: string
  emotion?: string
}

export interface ScriptScene {
  id: string
  no: string
  space: string
  location: string
  time: string
  characters: string
  goal: string
  blocks: ScriptBlock[]
}

export interface ScriptDocument {
  ep: number
  scenes: ScriptScene[]
}

export interface ProductionNeedGroup {
  key: string
  note: string
  items: string[]
  /** 待补条数：正文里没写地点、没标说话人的场次或对白，不算需求项，但交接前要补齐。 */
  pending?: number
}

function text(value: unknown): string {
  return String(value ?? '').trim()
}

function listOf(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === 'object') : []
}

/** 把纯文本关系解析成结构化行：认「甲 → 乙：类型」「甲 — 乙：类型」两种写法。 */
export function parseRelationText(value: unknown, previous: StoryRelation[] = []): StoryRelation[] {
  const lines = text(value)
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
  return lines.map((line, index) => {
    const match = line.match(/^(.+?)\s*(?:→|->|—)\s*(.+?)(?:：|:)\s*(.*)$/)
    const from = text(match?.[1] ?? line)
    const to = text(match?.[2] ?? '')
    const type = text(match?.[3] ?? '')
    // 姓名没变的关系，沿用原来的起步集与变化说明，改一行类型不该丢掉其余字段。
    const kept = previous.find((row) => row.from === from && row.to === to)
    return {
      id: kept?.id || `relation-${index + 1}`,
      from,
      to,
      type,
      startEp: kept?.startEp ?? '',
      change: kept?.change ?? '',
    }
  })
}

/** 结构化人物关系；旧版纯文本关系仍保留，作为迁移与兜底来源。 */
export function readStoryRelations(
  content: ContentStore,
  options: { includeBlank?: boolean } = {},
): StoryRelation[] {
  const raw = text(content['story.relationships']?.items)
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as unknown
      const rows = listOf(parsed)
        .map((row, index) => ({
          id: text(row.id) || `relation-${index + 1}`,
          from: text(row.from),
          to: text(row.to),
          type: text(row.type),
          startEp: text(row.startEp),
          change: text(row.change),
        }))
        // 关系编辑器要能看到刚点出来的空行，否则「新增关系」像没反应；
        // 故事卡、门禁与审核仍只看双方都写了的关系。
        .filter((row) => (options.includeBlank ? Boolean(row.id) : row.from || row.to))
      if (rows.length) return rows
    } catch {
      // 解析失败时继续使用旧文本。
    }
  }
  return parseRelationText(content.story?.relations)
}

export function relationSummary(relations: StoryRelation[]): string {
  return relations
    .map((row) => `${row.from || '人物甲'} → ${row.to || '人物乙'}：${row.type || '关系待补'}${row.startEp ? `；第 ${row.startEp} 集起` : ''}${row.change ? `：${row.change}` : ''}`)
    .join('\n')
}

/** 故事方案按固定字段读取；页面已展示的上游方案可作为兜底，缺字段仍返回空串。 */
export function readStoryPlan(content: ContentStore, fallback: Partial<StoryPlan> = {}): StoryPlan {
  const story = content.story ?? {}
  const idea = content.idea ?? {}
  const structuredRelations = relationSummary(readStoryRelations(content))
  return {
    oneLine: text(story.oneLine) || text(idea.selling) || text(fallback.oneLine),
    synopsis: text(story.synopsis) || text(idea.premise) || text(fallback.synopsis),
    theme: text(story.theme) || text(idea.theme) || text(fallback.theme),
    background: text(story.background) || text(fallback.background),
    mainline: text(story.mainline) || text(fallback.mainline),
    conflict: text(story.conflict) || text(fallback.conflict),
    ending: text(story.ending) || text(fallback.ending),
    relations: structuredRelations || text(story.relations) || text(fallback.relations),
  }
}

/** 剧集规划以服务端剧集行为骨架，本地确认与补充字段叠加。 */
export function readEpisodePlans(episodes: Record<string, unknown>[], content: ContentStore): EpisodePlan[] {
  return episodes
    .map((row) => Number(row.no))
    .filter((no) => no >= 1)
    .sort((left, right) => left - right)
    .map((no) => {
      const row = episodes.find((item) => Number(item.no) === no) ?? {}
      const local = content[`episode.${no}`] ?? {}
      return {
        no,
        title: text(row.title),
        goal: text(local.goal ?? row.goal),
        conflict: text(local.conflict ?? row.conflict),
        events: text(local.events ?? row.events),
        characters: text(local.characters ?? row.characters),
        development: text(local.development ?? row.development),
        result: text(local.result ?? row.result),
        hook: text(local.hook ?? row.hook),
        confirmed: Boolean(content[`episode.confirm.${no}`]?.confirmed),
      }
    })
}

function parseDoc(raw: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(raw) as unknown
    if (Array.isArray(parsed)) return { scenes: parsed }
    if (parsed && typeof parsed === 'object') return parsed as Record<string, unknown>
  } catch {
    return null
  }
  return null
}

/** 读取单集结构化正文；兼容数组与对象两种旧写法，无法解析时返回 null。 */
export function readScriptDocument(content: ContentStore, ep: number): ScriptDocument | null {
  const raw = text(content[`script.${ep}`]?.doc)
  if (!raw) return null
  const data = parseDoc(raw)
  if (!data) return null
  const scenes = listOf(data.scenes).map((row, index) => ({
    id: text(row.id) || `scene-${index + 1}`,
    no: text(row.no) || String(index + 1),
    space: text(row.space ?? row.interiorExterior),
    location: text(row.location),
    time: text(row.time),
    characters: text(row.characters ?? row.chars),
    goal: text(row.goal ?? row.sceneGoal),
    blocks: listOf(row.blocks).map((block, blockIndex) => ({
      id: text(block.id) || `block-${blockIndex + 1}`,
      type: text(block.type) as ScriptBlockType,
      speaker: text(block.speaker),
      text: text(block.text),
      tone: text(block.tone),
      emotion: text(block.emotion),
    })),
  }))
  return { ep, scenes }
}

export function readScriptDocuments(content: ContentStore, totalEpisodes: number): ScriptDocument[] {
  const list: ScriptDocument[] = []
  for (let no = 1; no <= totalEpisodes; no += 1) {
    const document = readScriptDocument(content, no)
    if (document) list.push(document)
  }
  return list
}

/** 已建立结构化正文的集，用于区分“有分镜”与“有可审核剧本正文”。 */
export function structuredEpisodeSet(content: ContentStore, totalEpisodes: number): number[] {
  return readScriptDocuments(content, totalEpisodes)
    .filter((document) => document.scenes.length > 0)
    .map((document) => document.ep)
}
