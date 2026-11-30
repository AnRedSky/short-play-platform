/**
 * 剧情连续性：把人物、场景、道具、服装与场次状态关联起来，并给出连续性检查与上游修改影响报告。
 * 全部按已写正文与状态记录计算，页面只展示与登记，不在这里写数据。
 */
import type { Row } from '../../../../services/types.ts'
import type { ContentStore } from '../model'
import type { ScriptScene } from './episode-script'
import { readStoryRelations } from './contracts'

export type StateObject = '人物' | '场景' | '道具' | '服装'
export type ContinuityLevel = '严重' | '一般' | '提示'

/** 第二层剧情状态：某个对象在某一场次前后发生了什么变化。 */
export interface StateTrack {
  id: string
  ep: number
  scene: string
  object: StateObject
  ref: string
  from: string
  to: string
  note: string
  at: string
}

export interface SceneCastState {
  name: string
  identity: string
  costume: string
  state: string
}

export interface ScenePropState {
  name: string
  holder: string
  state: string
}

export interface SceneStateRow {
  ep: number
  sceneId: string
  no: string
  location: string
  time: string
  chars: SceneCastState[]
  props: ScenePropState[]
  tracks: StateTrack[]
}

export interface ContinuityIssue {
  id: string
  level: ContinuityLevel
  check: string
  title: string
  detail: string
  ep: number
  scene: string
}

export type ImpactClass = '直接冲突' | '可能需要修改' | '仅需复核'

export interface ImpactItem {
  cls: ImpactClass
  ep: number
  scene: string
  label: string
  detail: string
}

export interface ImpactReport {
  object: string
  field: string
  from: string
  to: string
  items: ImpactItem[]
  counts: Record<ImpactClass, number>
  untouched: number
}

function text(value: unknown): string {
  return String(value ?? '').trim()
}

function listOf(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === 'object') : []
}

const OBJECTS: StateObject[] = ['人物', '场景', '道具', '服装']

/** 读取状态变化记录，按集与场次排序，保证同一对象的变化前后可比。 */
export function readStateTracks(content: ContentStore): StateTrack[] {
  const raw = text(content['state.track']?.items)
  if (!raw) return []
  try {
    return listOf(JSON.parse(raw))
      .map((row, index) => ({
        id: text(row.id) || `ST-${index + 1}`,
        ep: Number(row.ep) || 0,
        scene: text(row.scene),
        object: (OBJECTS.includes(text(row.object) as StateObject) ? text(row.object) : '人物') as StateObject,
        ref: text(row.ref),
        from: text(row.from),
        to: text(row.to),
        note: text(row.note),
        at: text(row.at),
      }))
      .filter((row) => row.ep > 0 && row.ref)
      .sort((left, right) => left.ep - right.ep || left.scene.localeCompare(right.scene))
  } catch {
    return []
  }
}

export function nextTrackId(tracks: StateTrack[]): string {
  const used = new Set(tracks.map((row) => row.id))
  let index = tracks.length + 1
  while (used.has(`ST-${String(index).padStart(3, '0')}`)) index += 1
  return `ST-${String(index).padStart(3, '0')}`
}

/** 单个对象在某一场次的状态：取本场之前最近一次状态变化，没有变化时回落到档案设定。 */
export function stateAt(tracks: StateTrack[], object: StateObject, ref: string, ep: number, scene: string): string {
  const rows = tracks.filter((row) => row.object === object && row.ref === ref)
  const before = rows.filter((row) => row.ep < ep || (row.ep === ep && row.scene.localeCompare(scene) <= 0))
  return before.at(-1)?.to ?? ''
}

export function buildSceneStates(input: {
  content: ContentStore
  characters: Row[]
  props: Row[]
  scenes: Array<{ ep: number; scene: ScriptScene }>
  tracks: StateTrack[]
}): SceneStateRow[] {
  const cast = new Map(
    input.characters.map((row) => {
      const id = text(row.id)
      const patch = input.content[`cast.${id}`] ?? {}
      return [text(row.name), { identity: text(patch.identity) || text(row.role), costume: text(patch.costume) || text(row.costume), state: text(patch.state) }]
    }),
  )
  return input.scenes.map(({ ep, scene }) => {
    const tracks = input.tracks.filter((row) => row.ep === ep && row.scene === scene.id)
    return {
      ep,
      sceneId: scene.id,
      no: scene.no,
      location: scene.location,
      time: scene.time,
      chars: scene.chars.map((name) => {
        const base = cast.get(name)
        const changed = stateAt(input.tracks, '人物', name, ep, scene.id)
        const costume = stateAt(input.tracks, '服装', name, ep, scene.id)
        return {
          name,
          identity: base?.identity ?? '',
          costume: costume || base?.costume || '',
          state: changed || base?.state || '',
        }
      }),
      props: input.props
        .filter((row) => {
          const name = text(row.name)
          if (!name) return false
          const mentioned = scene.blocks.some((block) => text(block.text).includes(name)) || scene.goal.includes(name)
          return mentioned || tracks.some((item) => item.object === '道具' && item.ref === name)
        })
        .map((row) => ({
          name: text(row.name),
          holder: stateAt(input.tracks, '道具', text(row.name), ep, scene.id) || text(row.owner),
          state: text(row.state),
        })),
      tracks,
    }
  })
}

const TIME_RANK: Record<string, number> = { 凌晨: 0, 清晨: 1, 晨: 1, 上午: 2, 日: 2, 白天: 2, 午后: 3, 下午: 3, 黄昏: 4, 傍晚: 4, 夜: 5, 深夜: 5, 晚: 5 }

function timeRank(value: string): number {
  const hit = Object.entries(TIME_RANK).find(([key]) => value.includes(key))
  return hit ? hit[1] : -1
}

/** 连续性检查八项：出场、身份、关系、状态、场景时间线、道具归属、服装状态、前后场冲突。 */
export function continuityChecks(input: {
  content: ContentStore
  characters: Row[]
  props: Row[]
  scenes: Array<{ ep: number; scene: ScriptScene }>
  tracks: StateTrack[]
}): ContinuityIssue[] {
  const list: ContinuityIssue[] = []
  const castNames = input.characters.map((row) => text(row.name)).filter(Boolean)
  const relations = readStoryRelations(input.content)
  const relationPairs = new Set(relations.flatMap((row) => [`${row.from}|${row.to}`, `${row.to}|${row.from}`]))
  const cast = new Map(
    input.characters.map((row) => [text(row.name), text(input.content[`cast.${text(row.id)}`]?.identity) || text(row.role)]),
  )

  for (const { ep, scene } of input.scenes) {
    const label = `第 ${ep} 集 / 第 ${scene.no} 场`
    for (const name of scene.chars) {
      if (castNames.length && !castNames.includes(name)) {
        list.push({
          id: `ct-cast-${ep}-${scene.id}-${name}`,
          level: '严重',
          check: '人物是否应该出场',
          title: `第 ${scene.no} 场出现体系外人物「${name}」`,
          detail: `${label}的出场人物不在人物体系里，身份与动机无法核对。`,
          ep,
          scene: scene.id,
        })
        continue
      }
      const identity = cast.get(name) ?? ''
      const latest = input.tracks.filter((row) => row.object === '人物' && row.ref === name && row.ep <= ep).at(-1)
      if (latest && identity && latest.to && !latest.to.includes(identity)) {
        list.push({
          id: `ct-identity-${ep}-${scene.id}-${name}`,
          level: '一般',
          check: '人物当前身份是否正确',
          title: `「${name}」在本场身份与最新状态不一致`,
          detail: `档案写的是「${identity}」，第 ${latest.ep} 集起状态是「${latest.to}」，本场没有交代身份变化。`,
          ep,
          scene: scene.id,
        })
      }
      if (latest && /离场|离开|死亡|失踪/.test(latest.to) && latest.ep <= ep) {
        list.push({
          id: `ct-absent-${ep}-${scene.id}-${name}`,
          level: '严重',
          check: '人物当前状态是否符合剧情',
          title: `「${name}」第 ${latest.ep} 集已离场，本场仍然出场`,
          detail: `第 ${latest.ep} 集登记为「${latest.to}」，${label}没有回归交代。`,
          ep,
          scene: scene.id,
        })
      }
    }
    const present = scene.chars.filter((name) => castNames.includes(name))
    if (present.length >= 2 && relations.length) {
      const pairMissing = present.some((left, index) => present.slice(index + 1).some((right) => !relationPairs.has(`${left}|${right}`)))
      if (pairMissing) {
        list.push({
          id: `ct-relation-${ep}-${scene.id}`,
          level: '提示',
          check: '人物当前关系是否正确',
          title: `第 ${scene.no} 场同场人物缺少关系定义`,
          detail: `${label}的「${present.join('、')}」里有人物对没有写入关系，关系变化无法比对。`,
          ep,
          scene: scene.id,
        })
      }
    }
    const costumeTracks = input.tracks.filter((row) => row.object === '服装' && row.ep === ep && row.scene === scene.id)
    if (new Set(costumeTracks.map((row) => row.ref)).size < costumeTracks.length) {
      list.push({
        id: `ct-costume-${ep}-${scene.id}`,
        level: '提示',
        check: '服装状态是否正确',
        title: `第 ${scene.no} 场同场登记了多次服装变化`,
        detail: `${label}同一人物被登记多次换装，需确认是否发生在本场之内。`,
        ep,
        scene: scene.id,
      })
    }
  }

  const byEp = new Map<number, Array<{ ep: number; scene: ScriptScene }>>()
  for (const row of input.scenes) byEp.set(row.ep, [...(byEp.get(row.ep) ?? []), row])
  for (const [ep, rows] of byEp) {
    const ordered = [...rows].sort((left, right) => left.scene.no.localeCompare(right.scene.no))
    ordered.forEach((row, index) => {
      const prev = ordered[index - 1]
      if (!prev) return
      const rankA = timeRank(prev.scene.time)
      const rankB = timeRank(row.scene.time)
      if (prev.scene.location && prev.scene.location === row.scene.location && rankA >= 0 && rankB >= 0 && rankB < rankA) {
        list.push({
          id: `ct-timeline-${ep}-${row.scene.id}`,
          level: '严重',
          check: '场景是否符合时间线',
          title: `第 ${row.scene.no} 场时间线倒置`,
          detail: `同一地点「${row.scene.location}」里，第 ${prev.scene.no} 场是${prev.scene.time}，第 ${row.scene.no} 场却是${row.scene.time}。`,
          ep,
          scene: row.scene.id,
        })
      }
    })
  }

  for (const prop of input.props) {
    const owner = text(prop.owner)
    const name = text(prop.name)
    if (!owner || !name) continue
    const holders = owner.split(/[→\-—>]/).map((row) => row.trim()).filter(Boolean)
    const unknown = holders.filter((row) => castNames.length && !castNames.includes(row))
    if (unknown.length) {
      list.push({
        id: `ct-prop-owner-${name}`,
        level: '一般',
        check: '道具归属是否正确',
        title: `道具「${name}」的归属人物不在体系`,
        detail: `道具档案的持有人是「${unknown.join('、')}」，人物体系里没有对应档案。`,
        ep: 0,
        scene: '',
      })
    }
  }

  const grouped = new Map<string, StateTrack[]>()
  for (const row of input.tracks) {
    const key = `${row.object}-${row.ref}`
    grouped.set(key, [...(grouped.get(key) ?? []), row])
  }
  for (const [key, rows] of grouped) {
    const ordered = [...rows].sort((left, right) => left.ep - right.ep || left.scene.localeCompare(right.scene))
    for (let index = 1; index < ordered.length; index += 1) {
      const prev = ordered[index - 1]
      const now = ordered[index]
      if (prev.to && now.from && prev.to !== now.from && !now.from.includes(prev.to)) {
        list.push({
          id: `ct-order-${key}-${now.id}`,
          level: '严重',
          check: '前后场是否存在逻辑冲突',
          title: `${key.split('-')[0]}「${key.split('-').slice(1).join('-')}」状态前后接不上`,
          detail: `第 ${prev.ep} 集结束在「${prev.to}」，第 ${now.ep} 集却从「${now.from}」开始，中间没有过渡。`,
          ep: now.ep,
          scene: now.scene,
        })
      }
    }
  }

  return list.sort((left, right) => left.ep - right.ep || left.level.localeCompare(right.level))
}

export function continuitySummary(issues: ContinuityIssue[]): { severe: number; normal: number; hint: number } {
  return {
    severe: issues.filter((row) => row.level === '严重').length,
    normal: issues.filter((row) => row.level === '一般').length,
    hint: issues.filter((row) => row.level === '提示').length,
  }
}

/** 上游修改影响：按旧值是否还写在正文、对象是否出场、下游是否引用分级。 */
export function buildImpactReport(input: {
  object: string
  field: string
  from: string
  to: string
  characters: Row[]
  props: Row[]
  scenes: Array<{ ep: number; scene: ScriptScene }>
  episodes: Row[]
}): ImpactReport {
  const from = text(input.from)
  const to = text(input.to)
  const items: ImpactItem[] = []
  const name = text(input.object)

  for (const { ep, scene } of input.scenes) {
    const body = [scene.goal, ...scene.blocks.map((block) => block.text)].join('\n')
    const position = `第 ${ep} 集 / 第 ${scene.no} 场`
    const related = scene.chars.includes(name) || scene.location.includes(name) || body.includes(name)
    const stale = from.length >= 2 && body.includes(from)
    if (stale) {
      items.push({ cls: '直接冲突', ep, scene: scene.id, label: position, detail: `正文里还写着「${from}」，与修改后的「${to || '新设定'}」冲突。` })
      continue
    }
    if (related) {
      items.push({ cls: '可能需要修改', ep, scene: scene.id, label: position, detail: `本场涉及「${name}」，需要按新设定复核动作与台词。` })
    }
  }

  for (const episode of input.episodes) {
    const body = [episode.title, episode.goal, episode.events, episode.characters, episode.development, episode.result, episode.hook].map(text).join('\n')
    if (!body) continue
    if (from.length >= 2 && body.includes(from)) {
      items.push({ cls: '直接冲突', ep: Number(episode.no), scene: '', label: `第 ${episode.no} 集大纲`, detail: `大纲里还写着「${from}」。` })
    } else if (body.includes(name)) {
      items.push({ cls: '仅需复核', ep: Number(episode.no), scene: '', label: `第 ${episode.no} 集大纲`, detail: `大纲提到「${name}」，确认集目标是否需要跟着调整。` })
    }
  }

  const counts: Record<ImpactClass, number> = {
    直接冲突: items.filter((row) => row.cls === '直接冲突').length,
    可能需要修改: items.filter((row) => row.cls === '可能需要修改').length,
    仅需复核: items.filter((row) => row.cls === '仅需复核').length,
  }
  const touched = new Set(items.map((row) => `${row.ep}-${row.scene}`))
  const untouched = Math.max(0, input.scenes.length - touched.size)
  return { object: input.object, field: input.field, from, to, items, counts, untouched }
}
