/**
 * AI 编剧助手：把当前页面与作品上下文整理成明确输入，按生成、修改、分析三种模式产出候选或检查结论。
 * 演示环境不接模型，规则结果一律先进入候选，不直接改正文。
 */
import type { ContentStore } from '../model'
import type { ScriptScene, ScriptBlock } from './episode-script'

export type AssistantMode = 'generate' | 'revise' | 'analyze'

export interface AssistantContext {
  project: string
  goal: string
  story: { oneLine: string; mainline: string; conflict: string; relations: string; confirmed: string }
  characters: Array<{ name: string; identity: string; costume: string }>
  episode: { no: number; title: string; goal: string; hook: string; confirmed: string }
  scene: { id: string; no: string; location: string; time: string; space: string; chars: string[]; goal: string; blocks: number; excerpt: string } | null
  neighbours: Array<{ no: number; title: string; goal: string }>
  missing: string[]
}

export interface AssistantCandidate {
  id: string
  mode: AssistantMode
  title: string
  summary: string
  target: 'scene' | 'scene-goal' | 'block' | 'none'
  ep: number
  sceneId: string
  blockId: string
  before: string
  after: string
  note: string
  /** 生成模式附带可直接落库的场次草稿。 */
  draft: { location: string; space: string; time: string; chars: string[]; goal: string; blocks: Array<{ type: ScriptBlock['type']; speaker: string; text: string }> } | null
}

export interface AssistantFinding {
  level: '严重' | '一般' | '提示'
  label: string
  detail: string
}

export interface AssistantResult {
  mode: AssistantMode
  title: string
  lead: string
  contextNote: string
  findings: AssistantFinding[]
  steps: string[]
  candidate: AssistantCandidate | null
}

export const ASSISTANT_MODES: Array<{ key: AssistantMode; label: string; note: string }> = [
  { key: 'generate', label: '生成', note: '按当前场次与上下文写一个新场次' },
  { key: 'revise', label: '修改', note: '按你的要求改写当前场次目标或首段' },
  { key: 'analyze', label: '分析', note: '检查连续性、人物行为与剧情质量' },
]

function text(value: unknown): string {
  return String(value ?? '').trim()
}

/** 上下文只取当前任务需要的部分：故事方案、相关人物、本集大纲、当前场次与前后集。 */
export function buildAssistantContext(input: {
  content: ContentStore
  project?: { name?: string; genre?: string; audience?: string } | null
  ep: number
  episodes: Array<{ no: number; title: string; goal: string; hook: string }>
  scenes: ScriptScene[]
  sceneId?: string
  characters: Array<{ name: string; identity: string; costume: string }>
}): AssistantContext {
  const story = input.content.story ?? {}
  const episode = input.episodes.find((row) => Number(row.no) === input.ep)
  const scene = input.scenes.find((row) => row.id === input.sceneId) ?? input.scenes[0] ?? null
  const neighbours = input.episodes
    .filter((row) => Math.abs(Number(row.no) - input.ep) === 1)
    .sort((left, right) => Number(left.no) - Number(right.no))
    .map((row) => ({ no: Number(row.no), title: text(row.title), goal: text(row.goal) }))
  const missing = [
    text(story.oneLine) ? '' : '故事一句话',
    text(story.mainline) ? '' : '故事主线',
    text(input.content['story.confirm']?.confirmed) ? '' : '故事方案确认',
    input.characters.length ? '' : '人物设定',
    text(episode?.goal) ? '' : '本集大纲目标',
    scene ? '' : '本集场次',
  ].filter(Boolean)
  return {
    project: text(input.project?.name) || '当前项目',
    goal: text(input.content.idea?.goal) || text(story.oneLine) || '尚未写创作目标',
    story: {
      oneLine: text(story.oneLine),
      mainline: text(story.mainline),
      conflict: text(story.conflict),
      relations: text(story.relations),
      confirmed: text(input.content['story.confirm']?.confirmed),
    },
    characters: input.characters,
    episode: {
      no: input.ep,
      title: text(episode?.title) || `第 ${input.ep} 集`,
      goal: text(episode?.goal),
      hook: text(episode?.hook),
      confirmed: text(input.content['episode.confirm']?.confirmed),
    },
    scene: scene
      ? {
          id: scene.id,
          no: scene.no,
          location: scene.location,
          time: scene.time,
          space: scene.space,
          chars: scene.chars,
          goal: scene.goal,
          blocks: scene.blocks.length,
          excerpt: scene.blocks.find((block) => text(block.text))?.text.slice(0, 60) ?? '',
        }
      : null,
    neighbours,
    missing,
  }
}

/** 上下文标签：面板顶部直接展示这次到底读到了什么。 */
export function contextChips(context: AssistantContext): string[] {
  return [
    context.story.oneLine ? '故事方案' : '故事方案缺失',
    `${context.characters.length} 位人物`,
    context.episode.title,
    context.scene ? `第 ${context.scene.no} 场` : '未选场次',
    context.neighbours.length ? `前后集 ${context.neighbours.map((row) => `E${row.no}`).join('、')}` : '无前后集',
  ]
}

export function contextPrompt(context: AssistantContext): string {
  const parts = [
    `作品：${context.project}`,
    context.story.oneLine ? `故事：${context.story.oneLine}` : '',
    context.characters.length ? `人物：${context.characters.map((row) => `${row.name}${row.identity ? `（${row.identity}）` : ''}`).join('、')}` : '',
    `本集：第 ${context.episode.no} 集「${context.episode.title}」${context.episode.goal ? `，目标：${context.episode.goal}` : ''}`,
    context.scene
      ? `当前场次：第 ${context.scene.no} 场 ${context.scene.location} · ${context.scene.space} · ${context.scene.time} · ${context.scene.chars.join('、') || '人物待定'}`
      : '当前场次：未选中',
    context.neighbours.length ? `前后集：${context.neighbours.map((row) => `第 ${row.no} 集「${row.title}」`).join('；')}` : '',
  ].filter(Boolean)
  return parts.join('\n')
}

function candidateId(mode: AssistantMode): string {
  return `AC-${mode}-${Date.now().toString(36)}`
}

/** 修改指令里的三个可识别要求：时间、语气强度、冲突密度；识别不到时按“收紧到可拍摄”处理。 */
export function runAssistant(input: {
  mode: AssistantMode
  instruction: string
  context: AssistantContext
  findings?: AssistantFinding[]
}): AssistantResult {
  const instruction = text(input.instruction)
  const context = input.context
  const contextNote = context.missing.length
    ? `上下文缺口：${context.missing.join('、')}；结果仍按已有内容生成。`
    : `已读取故事方案、${context.characters.length} 位人物、本集大纲、当前场次与前后集。`

  if (input.mode === 'analyze') {
    const findings = input.findings ?? []
    return {
      mode: 'analyze',
      title: '连续性检查结论',
      lead: findings.length ? `共发现 ${findings.length} 条需要注意的问题。` : '当前场次与上下文没有明显冲突。',
      contextNote,
      findings,
      steps: ['逐条核对场次目标与人物状态', '确认后到对应场次修改，或生成改写候选'],
      candidate: null,
    }
  }

  if (input.mode === 'revise') {
    const scene = context.scene
    if (!scene) {
      return {
        mode: 'revise',
        title: '缺少可修改的场次',
        lead: '当前集还没有场次，先生成场次再改写。',
        contextNote,
        findings: [],
        steps: ['切到结构化正文新增一个场次'],
        candidate: null,
      }
    }
    const before = scene.goal || scene.excerpt || '（本场还没有目标）'
    const night = /雨夜|夜|下雨/.test(instruction)
    const tighten = /收紧|精简|缩短|更快/.test(instruction)
    const conflict = /冲突|对抗|争执|压力/.test(instruction)
    const after = [
      night ? `把本场时间落到雨夜：${before.replace(/^把本场时间落到[^：]*：/, '')}` : before,
      tighten ? '；删掉铺垫，直接让双方在第一个动作里表态' : '',
      conflict ? '；让对手在本场拿到一个筹码，主角被迫让步' : '',
    ]
      .join('')
      .replace(/；$/, '')
    return {
      mode: 'revise',
      title: '场次目标改写候选',
      lead: `按「${instruction || '收紧本场'}」改写第 ${scene.no} 场，未采用前正文不变。`,
      contextNote,
      findings: [],
      steps: ['核对改后目标是否符合本集大纲', '采用后写入本场目标，并标记需要重新审核'],
      candidate: {
        id: candidateId('revise'),
        mode: 'revise',
        title: `第 ${scene.no} 场目标改写`,
        summary: '只改场次目标，不动已写内容块。',
        target: 'scene-goal',
        ep: context.episode.no,
        sceneId: scene.id,
        blockId: '',
        before,
        after,
        note: `指令：${instruction || '收紧本场'}`,
        draft: null,
      },
    }
  }

  const scene = context.scene
  const chars = (scene?.chars.length ? scene.chars : context.characters.slice(0, 2).map((row) => row.name)).filter(Boolean)
  const location = scene?.location || '旧邮局 · 柜台'
  const time = /雨夜/.test(instruction) ? '雨夜' : scene?.time || '夜'
  const goal = instruction && !/生成|新场次/.test(instruction)
    ? instruction
    : `第 ${context.episode.no} 集新场次：让${chars[0] || '主角'}在${location}拿到一个阶段答案，同时暴露新的代价`
  return {
    mode: 'generate',
    title: '新场次草稿',
    lead: `按当前上下文补一个 ${time} 场，出场 ${chars.join('、') || '待定'}，先进候选。`,
    contextNote,
    findings: [],
    steps: ['核对场次目标与集尾钩子是否一致', '采用后追加到本集末尾，再补对白与转场'],
    candidate: {
      id: candidateId('generate'),
      mode: 'generate',
      title: `第 ${context.episode.no} 集新增场次`,
      summary: `${location} · ${time} · ${chars.join('、') || '人物待定'}`,
      target: 'scene',
      ep: context.episode.no,
      sceneId: '',
      blockId: '',
      before: '',
      after: [goal, `${chars[0] || '主角'}走进${location}，把手里那件东西放到台面上。`, `${chars[1] || '对手'}：这件事到此为止。`].join('\n'),
      note: '生成草稿，未采用前不写入本集正文',
      draft: {
        location,
        space: scene?.space || '内景',
        time,
        chars,
        goal,
        blocks: [
          { type: 'action', speaker: '', text: `${chars[0] || '主角'}走进${location}，把手里那件东西放到台面上，动作比平时慢半拍。` },
          { type: 'dialogue', speaker: chars[1] || chars[0] || '对手', text: '这件事到此为止，别再往下查。' },
          { type: 'dialogue', speaker: chars[0] || '主角', text: '你早就知道，只是没打算告诉我。' },
        ],
      },
    },
  }
}
