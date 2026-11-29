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
}

function text(value: unknown): string {
  return String(value ?? '').trim()
}

function listOf(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === 'object') : []
}

/** 故事方案按固定字段读取，缺字段时返回空串，避免页面各取各的默认值。 */
export function readStoryPlan(content: ContentStore): StoryPlan {
  const story = content.story ?? {}
  return {
    oneLine: text(story.oneLine),
    synopsis: text(story.synopsis),
    theme: text(story.theme),
    background: text(story.background),
    mainline: text(story.mainline),
    conflict: text(story.conflict),
    ending: text(story.ending),
    relations: text(story.relations),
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
