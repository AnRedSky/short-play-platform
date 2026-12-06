/**
 * 分集剧本领域逻辑：场次结构、六类内容块、场次检查、分层生成与局部改写候选。
 * 剧本正文只存在本地内容层 script.N.doc，生成结果先形成候选，用户采用后才落盘。
 */
import type { ContentStore } from '../model'
import type { GateCheck, GateResult } from './gates'
import { isUnfilled } from './unfilled'
import type { Row } from '../../../../services/types.ts'

export type ScriptBlockType = 'action' | 'dialogue' | 'behavior' | 'narration' | 'context' | 'transition'

export interface ScriptBlockTypeMeta {
  key: ScriptBlockType
  label: string
  hint: string
}

export const SCRIPT_BLOCK_TYPES: ScriptBlockTypeMeta[] = [
  { key: 'action', label: '动作描述', hint: '写人物动作、环境变化与可见细节。' },
  { key: 'dialogue', label: '人物对白', hint: '写人物此刻说出口的话，不加解释。' },
  { key: 'behavior', label: '人物行为', hint: '写人物的选择、习惯动作与潜台词表现。' },
  { key: 'narration', label: '旁白', hint: '写画外音或字幕旁白。' },
  { key: 'context', label: '情境说明', hint: '补必要的前情、时间或空间说明。' },
  { key: 'transition', label: '转场说明', hint: '例如：切至次日清晨，邮局门口。' },
]

export const SPACE_OPTIONS = ['内景', '外景', '内外景']

export interface ScriptBlock {
  id: string
  type: ScriptBlockType
  speaker: string
  tone: string
  text: string
}

export interface ScriptScene {
  id: string
  no: string
  location: string
  space: string
  time: string
  chars: string[]
  goal: string
  blocks: ScriptBlock[]
}

export interface ScriptDoc {
  scenes: ScriptScene[]
  structureConfirmed: string
}

export interface SceneCheck {
  key: 'timeline' | 'cast' | 'continuity' | 'link'
  label: string
  ok: boolean
  items: string[]
}

export interface ScriptOutline {
  title?: string
  goal?: string
  conflict?: string
  events?: string
  hook?: string
  characters?: string
}

export interface StructureInput {
  outline: ScriptOutline
  characters: string[]
  locations: string[]
  existing?: ScriptScene[]
}

const TIME_ORDER: Array<[RegExp, number]> = [
  [/凌晨/, 0],
  [/清晨|晨/, 1],
  [/上午|日|白天/, 2],
  [/午后|下午/, 3],
  [/黄昏|傍晚/, 4],
  [/夜|深夜|晚/, 5],
]

function text(value: unknown): string {
  return String(value ?? '').trim()
}

function uid(prefix: string): string {
  return `${prefix}-${Math.random().toString(36).slice(2, 9)}`
}

function splitNames(value: unknown): string[] {
  return [...new Set(text(value).split(/[、,，;；/]/).map((row) => row.trim()).filter(Boolean))]
}

/** 没有正文时按已有分镜搭一份可编辑骨架，编辑与审核都从这里取同一份场次。 */
export function docFromShots(shots: Row[], locations: Row[] = []): ScriptScene[] {
  const groups = new Map<string, Row[]>()
  for (const shot of shots) {
    const key = text(shot.scene) || '01'
    groups.set(key, [...(groups.get(key) ?? []), shot])
  }
  return [...groups.entries()]
    .sort(([left], [right]) => Number(left) - Number(right))
    .map(([no, list]) => {
      const locationId = String(list[0]?.refs ?? '').match(/LC-\d+/)?.[0] ?? ''
      const location = locations.find((row) => text(row.id) === locationId)
      const time = text(list[0]?.time) || text(location?.type)
      const space = /内/.test(time) && /外/.test(time) ? '内外景' : /内/.test(time) ? '内景' : /外/.test(time) ? '外景' : ''
      return {
        id: `s-${no}`,
        no,
        location: text(location?.name) || text(list[0]?.location),
        space,
        time,
        chars: [...new Set(list.flatMap((shot) => splitNames(shot.chars)))],
        goal: text(list[0]?.desc).slice(0, 40),
        blocks: list.flatMap((shot) => {
          const blocks: ScriptBlock[] = [blockOf('action', text(shot.desc))]
          if (text(shot.line)) {
            blocks.push(blockOf('dialogue', text(shot.line), splitNames(shot.chars)[0] ?? ''))
          }
          return blocks
        }),
      }
    })
}

function blockOf(type: ScriptBlockType, value: string, speaker = '', tone = ''): ScriptBlock {
  return { id: uid('b'), type, speaker, tone, text: value }
}

function normalizeBlock(raw: unknown): ScriptBlock {
  const row = (raw ?? {}) as Record<string, unknown>
  const type = text(row.type) as ScriptBlockType
  return {
    id: text(row.id) || uid('b'),
    type: SCRIPT_BLOCK_TYPES.some((entry) => entry.key === type) ? type : 'action',
    speaker: text(row.speaker),
    tone: text(row.tone),
    text: text(row.text),
  }
}

function normalizeScene(raw: unknown, index: number): ScriptScene {
  const row = (raw ?? {}) as Record<string, unknown>
  const time = text(row.time)
  const space = text(row.space) || (/内/.test(time) && /外/.test(time) ? '内外景' : /内/.test(time) ? '内景' : /外/.test(time) ? '外景' : '')
  const chars = Array.isArray(row.chars) ? row.chars.map(text).filter(Boolean) : splitNames(row.chars)
  const blocks = Array.isArray(row.blocks) ? row.blocks.map(normalizeBlock) : []
  return {
    id: text(row.id) || uid('s'),
    no: text(row.no) || String(index + 1).padStart(2, '0'),
    location: text(row.location),
    space,
    time,
    chars,
    goal: text(row.goal),
    blocks,
  }
}

/** 兼容旧版只有场次与四类内容块的正文，读入时补齐内外景、场次目标与人物数组。 */
export function normalizeScriptDoc(raw: unknown): ScriptDoc {
  if (Array.isArray(raw)) {
    return { scenes: raw.map(normalizeScene), structureConfirmed: '' }
  }
  const row = (raw ?? {}) as Record<string, unknown>
  const scenes = Array.isArray(row.scenes) ? row.scenes.map(normalizeScene) : []
  return { scenes, structureConfirmed: text(row.structureConfirmed) }
}

export function parseScriptDoc(doc: unknown): ScriptDoc {
  const value = text(doc)
  if (!value) return { scenes: [], structureConfirmed: '' }
  try {
    return normalizeScriptDoc(JSON.parse(value))
  } catch {
    return { scenes: [], structureConfirmed: '' }
  }
}

export function readScriptDoc(content: ContentStore, ep: number): ScriptDoc {
  return parseScriptDoc(content[`script.${ep}`]?.doc)
}

export function serializeScriptDoc(doc: ScriptDoc): string {
  return JSON.stringify({ scenes: doc.scenes, structureConfirmed: doc.structureConfirmed })
}

function timeRank(value: string): number {
  for (const [pattern, rank] of TIME_ORDER) if (pattern.test(value)) return rank
  return -1
}

/** 场次检查：时间线、人物出场、场景连续性与前后场衔接，四项结论都落在场次序号上。 */
export function sceneChecks(scenes: ScriptScene[], characters: string[] = []): SceneCheck[] {
  const timeline: string[] = []
  const cast: string[] = []
  const continuity: string[] = []
  const link: string[] = []
  const known = new Set(characters.filter(Boolean))

  scenes.forEach((scene, index) => {
    const label = `第 ${scene.no || index + 1} 场`
    if (!scene.time) timeline.push(`${label}没有标注时间`)
    if (!scene.chars.length) cast.push(`${label}没有出场人物`)
    const strangers = scene.chars.filter((name) => known.size > 0 && !known.has(name))
    if (strangers.length) cast.push(`${label}的人物不在人物体系：${strangers.join('、')}`)
    if (!scene.location) continuity.push(`${label}没有填写地点`)
    if (!scene.space) continuity.push(`${label}没有标注内景或外景`)
    if (!scene.goal) link.push(`${label}没有场次目标`)
    if (!scene.blocks.some((block) => text(block.text))) link.push(`${label}还没有可读内容`)

    const prev = scenes[index - 1]
    if (!prev) return
    if (prev.location && prev.location === scene.location) {
      const rankA = timeRank(prev.time)
      const rankB = timeRank(scene.time)
      if (rankA >= 0 && rankB >= 0 && rankB < rankA) {
        timeline.push(`第 ${scene.no} 场时间早于第 ${prev.no} 场，但两场同地点`)
      }
      if (prev.space && scene.space && prev.space !== scene.space) {
        continuity.push(`第 ${prev.no}、${scene.no} 场同地点却内外景不一致`)
      }
    }
    if (prev.location && scene.location && prev.location !== scene.location) {
      const hasTurn = prev.blocks.some((block) => block.type === 'transition' && text(block.text))
      if (!hasTurn) link.push(`第 ${prev.no} 场换到第 ${scene.no} 场，缺少转场说明`)
    }
  })

  return [
    { key: 'timeline', label: '时间线', ok: timeline.length === 0, items: timeline },
    { key: 'cast', label: '人物出场', ok: cast.length === 0, items: cast },
    { key: 'continuity', label: '场景连续性', ok: continuity.length === 0, items: continuity },
    { key: 'link', label: '前后场衔接', ok: link.length === 0, items: link },
  ]
}

function eventLines(events: string): string[] {
  return events
    .split(/\n|；|;/)
    .map((row) => row.trim())
    .filter(Boolean)
}

function beatCast(input: StructureInput, index: number): string[] {
  const planned = splitNames(input.outline.characters)
  const pool = planned.length ? planned : input.characters.slice(0, 3)
  if (!pool.length) return []
  if (index === 0) return pool.slice(0, 2)
  if (index === 1) return pool.slice(0, Math.min(3, pool.length))
  if (index === 2) return pool
  return [pool[0]]
}

function sceneLocation(input: StructureInput, index: number): string {
  const names = input.locations.filter(Boolean)
  if (names.length) return names[index % names.length]
  const fallback = ['旧城邮局 · 柜台', '出租屋 · 客厅', '旧城区天台', '巷口 · 街道']
  return fallback[index % fallback.length]
}

/** 按单集大纲生成场次结构候选；只在用户采用后才替换正文场次。 */
export function generateSceneStructure(input: StructureInput): ScriptScene[] {
  const goal = input.outline.goal || `推进《${input.outline.title || '本集'}》的主要矛盾`
  const conflict = input.outline.conflict || '双方对同一件事的解释相反'
  const events = eventLines(input.outline.events || '')
  const hook = input.outline.hook || '结尾停在未说完的一句话上'
  const beats = [
    { tag: '开场', space: '外景', time: '日', goal: `${goal}；先把本集处境落地` },
    { tag: '推进', space: '内景', time: '黄昏', goal: `把关键线索摆到台面：${events[0] || conflict}` },
    { tag: '对峙', space: '内景', time: '夜', goal: `立场对撞：${conflict}` },
    { tag: '收束', space: '外景', time: '深夜', goal: `收束本集并抛悬念：${hook}` },
  ]
  return beats.map((beat, index) => ({
    id: uid('s'),
    no: String(index + 1).padStart(2, '0'),
    location: sceneLocation(input, index),
    space: beat.space,
    time: beat.time,
    chars: beatCast(input, index),
    goal: beat.goal,
    blocks: [
      blockOf('context', `${beat.time} · ${beat.space}。本场承担「${beat.tag}」功能，接续上一场的结果。`),
      blockOf('action', `【${beat.tag}】${events[index] || conflict}。镜头先给环境，再落到人物的手和眼睛。`),
    ],
  }))
}

function leadOf(scene: ScriptScene, input: StructureInput): [string, string] {
  const pool = scene.chars.length ? scene.chars : input.characters
  const first = pool[0] || '主角'
  const second = pool[1] || pool[0] || '对手'
  return [first, second]
}

/** 按场次逐个生成内容；同一场的生成不触碰其它场次。 */
export function generateSceneBlocks(scene: ScriptScene, input: StructureInput, variant = 0): ScriptBlock[] {
  const [lead, rival] = leadOf(scene, input)
  const goal = scene.goal || input.outline.goal || '推进本场目标'
  const conflict = input.outline.conflict || '双方各有一半道理'
  const hook = input.outline.hook || '门外传来脚步声'
  const lines = [
    `【${scene.time || '时间未定'} · ${scene.space || '内外景未定'}】${scene.location || '地点待定'}。${goal}。`,
    variant % 2 === 0
      ? `${lead}停在门口，手在门把上停了两秒才推开。屋里的光先落在${rival}脸上。`
      : `${lead}把东西放在桌上，没有坐下；${rival}抬头看了一眼，又低头继续手上的动作。`,
  ]
  return [
    blockOf('context', lines[0]),
    blockOf('action', lines[1]),
    blockOf('dialogue', variant % 2 === 0 ? `你早就知道，是不是？` : `这件事我不打算再瞒。`, lead, '压低声音，克制'),
    blockOf('behavior', `${rival}没有立刻回答，先把桌面上的东西收到一边，才抬眼。`, rival, '回避对视'),
    blockOf('dialogue', variant % 2 === 0 ? `知道和说出来是两件事。` : `那你想听哪一句？`, rival, '平静，带刺'),
    blockOf('behavior', `${lead}的手指在桌沿敲了一下，停住。`, lead, '强压情绪'),
    blockOf('action', `${conflict}在这一刻被摆到明面上，两人都没有退。`),
    blockOf('transition', `切至${hook}`),
  ]
}

/** 场次续写：只在本场末尾追加内容，保持前面段落不动。 */
export function continueSceneBlocks(scene: ScriptScene, input: StructureInput, variant = 0): ScriptBlock[] {
  const [lead, rival] = leadOf(scene, input)
  if (variant % 2 === 0) {
    return [
      blockOf('behavior', `${rival}把椅子往后推了半步，这个动作让${lead}确定自己没有猜错。`, rival, '退半步'),
      blockOf('dialogue', `你要的是答案，还是让我认错？`, rival, '语速放慢'),
      blockOf('action', `${lead}没有接话，把随身的信封推到桌子中间。`),
    ]
  }
  return [
    blockOf('narration', `这一年里，${lead}第一次觉得旧城区的雨声这么吵。`),
    blockOf('behavior', `${lead}把窗户推开一条缝，冷风把桌上的纸吹起一角。`, lead, '借动作压住情绪'),
    blockOf('dialogue', `明天之前，你还有一次改口的机会。`, lead, '很轻，但不容拒绝'),
  ]
}

export function generateDialogueBlock(scene: ScriptScene, input: StructureInput, variant = 0): ScriptBlock {
  const [lead, rival] = leadOf(scene, input)
  const speaker = variant % 2 === 0 ? rival : lead
  const lines = variant % 2 === 0
    ? ['信是你寄的，地址也是你写的。', '我不问你为什么，只问你还剩几封。', '你要真想知道，就别再让别人替你问。']
    : ['我可以当作没看见，但你要给我一个理由。', '这一次我不替你兜着。', '你说的每一句，我都会记住。']
  return blockOf('dialogue', lines[variant % lines.length], speaker, variant % 2 === 0 ? '平静，压着火' : '低声，试探')
}

/** 动作扩写只补可见细节，不改变动作方向。 */
export function expandBlockText(block: ScriptBlock): string {
  const base = text(block.text)
  if (!base) return '把人物动作、环境变化与镜头能拍到的细节写具体。'
  if (block.type === 'dialogue') return `${base}（补一句动作提示：说完后停顿半拍，视线移开。）`
  return `${base} 镜头贴近，能看清手上的细小动作；背景声压低，只留呼吸和远处一两声环境音。`
}

const REWRITE_STYLES = ['更克制', '更锋利', '更口语', '更有画面']

/** 局部改写只产出候选文本，采用后才替换原段落。 */
export function rewriteBlockText(block: ScriptBlock, style = 0): string {
  const base = text(block.text)
  const pick = REWRITE_STYLES[style % REWRITE_STYLES.length]
  if (!base) return `${pick}的写法：先用一个具体动作起句，再补一句留白。`
  if (block.type === 'dialogue') {
    if (pick === '更克制') return base.replace(/[！!]/g, '。').replace(/你早就知道，是不是？/, '你应该早就知道。')
    if (pick === '更锋利') return `${base.replace(/[。]$/, '')}。别再绕了。`
    if (pick === '更口语') return base.replace(/是否/g, '是不是').replace(/并未/g, '没')
    return `（他把话说得很慢）${base}`
  }
  const stripped = base.replace(/[。.]$/, '')
  if (pick === '更克制') return `${stripped}，动作放轻，没有多余解释。`
  if (pick === '更锋利') return `${stripped}，没有一丝犹豫。`
  if (pick === '更口语') return `${stripped}——就这么回事。`
  return `${base} 画面停在最后一个动作上，不解释。`
}

/** 修改前后差异：按场次与段落逐个比对，只描述变化，不改写原文。 */
export function describeDiff(before: ScriptScene[], after: ScriptScene[]): string[] {
  const lines: string[] = []
  if (before.length !== after.length) lines.push(`场次数量 ${before.length} → ${after.length}`)
  const count = Math.max(before.length, after.length)
  for (let index = 0; index < count; index += 1) {
    const small = before[index]
    const next = after[index]
    if (!small && next) {
      lines.push(`新增第 ${next.no} 场：${next.location || '地点待定'}，${next.blocks.length} 段内容`)
      continue
    }
    if (small && !next) {
      lines.push(`删除第 ${small.no} 场：${small.location || '地点待定'}`)
      continue
    }
    if (!small || !next) continue
    const change: string[] = []
    if (small.location !== next.location) change.push(`地点 ${small.location || '空'} → ${next.location || '空'}`)
    if (small.time !== next.time) change.push(`时间 ${small.time || '空'} → ${next.time || '空'}`)
    if (small.space !== next.space) change.push(`内外景 ${small.space || '空'} → ${next.space || '空'}`)
    if (small.goal !== next.goal) change.push(`场次目标改为「${clip(next.goal, 32)}」`)
    if (small.chars.join('、') !== next.chars.join('、')) change.push(`出场人物 ${small.chars.join('、') || '空'} → ${next.chars.join('、') || '空'}`)
    if (small.blocks.length !== next.blocks.length) change.push(`段落 ${small.blocks.length} → ${next.blocks.length}`)
    const edited = small.blocks.filter((block, at) => next.blocks[at] && next.blocks[at].text !== block.text).length
    if (edited) change.push(`${edited} 段文字被改写`)
    if (change.length) lines.push(`第 ${next.no} 场：${change.join('；')}`)
  }
  if (!lines.length) lines.push('内容与当前版本一致，没有可应用的差异')
  return lines.slice(0, 8)
}

function clip(value: string, size = 44): string {
  return value.length > size ? `${value.slice(0, size)}…` : value
}

/** 段落级差异：给出改前改后原文，供候选弹窗逐条对照。 */
export function blockDiff(before: string, after: string): string[] {
  return [`改前：${clip(before) || '（空）'}`, `改后：${clip(after) || '（空）'}`]
}

/** 场次字段、内容块、顺序与结构确认四项齐备，才认为本集剧本可交付审核。 */
export function checkEpisodeScriptGate(doc: ScriptDoc, characters: string[] = []): GateResult {
  const scenes = doc.scenes
  // 地点是「未标注场景」这类占位值时，字段看着非空，实际没写；判齐必须按占位口径来。
  const filled = scenes.filter((scene) => !isUnfilled(scene.location) && scene.time && scene.space && scene.goal && scene.chars.length)
  const placeholderScenes = scenes.filter((scene) => isUnfilled(scene.location)).map((scene) => `第 ${scene.no} 场`)
  const blocks = scenes.flatMap((scene) => scene.blocks).filter((block) => text(block.text))
  const hasAction = blocks.some((block) => block.type === 'action')
  const hasDialogue = blocks.some((block) => block.type === 'dialogue')
  const unlabelled = blocks.filter((block) => block.type === 'dialogue' && isUnfilled(block.speaker)).length
  const checks4 = sceneChecks(scenes, characters)
  const blocking = checks4.filter((check) => check.key === 'timeline' || check.key === 'link')
  const sceneNote = `${filled.length}/${scenes.length} 场具备地点、内外景、时间、目标与人物`
  const checks: GateCheck[] = [
    {
      key: 'scenes',
      label: '场次字段完整',
      ok: scenes.length > 0 && filled.length === scenes.length,
      note: placeholderScenes.length
        ? `${sceneNote}；${placeholderScenes.slice(0, 3).join('、')}${placeholderScenes.length > 3 ? ` 等 ${placeholderScenes.length} 场` : ''}地点仍是占位`
        : sceneNote,
    },
    {
      key: 'blocks',
      label: '内容块可用',
      ok: blocks.length > 0 && hasAction && hasDialogue && unlabelled === 0,
      note: blocks.length
        ? `${blocks.length} 段内容，${hasAction ? '含动作' : '缺动作'}、${hasDialogue ? '含对白' : '缺对白'}${unlabelled ? `；${unlabelled} 句对白没标说话人` : ''}`
        : '还没有写入任何内容',
    },
    {
      key: 'order',
      label: '场次顺序无冲突',
      ok: blocking.every((check) => check.ok),
      note: blocking.every((check) => check.ok) ? '时间线与前后场衔接未发现冲突' : blocking.flatMap((check) => check.items).slice(0, 3).join('；'),
    },
    {
      key: 'structure',
      label: '场次结构已确认',
      ok: Boolean(text(doc.structureConfirmed)),
      note: text(doc.structureConfirmed) ? `确认于 ${doc.structureConfirmed}` : '先确认场次结构，再逐场生成内容',
    },
  ]
  const blockers = checks.filter((check) => !check.ok).map((check) => `${check.label}：${check.note}`)
  return { ok: blockers.length === 0, checks, blockers }
}
