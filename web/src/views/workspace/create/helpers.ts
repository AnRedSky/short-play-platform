/** 创作工作台共用类型与换算：顶部阶段、左侧流程步骤与两侧面板都从这里取口径。 */
import type { Row } from '../../../mock/db'

export type StageKey = 'script' | 'assets' | 'storyboard' | 'video' | 'voice' | 'cut' | 'delivery'

export type StageIcon = 'script' | 'cast' | 'storyboard' | 'video' | 'voice' | 'cut' | 'download'

/** 阶段内部的流程步骤，左侧“流程工作导航”逐条列出。 */
export interface StageStep {
  key: string
  label: string
  hint: string
}

export interface StageDef {
  key: StageKey
  label: string
  summary: string
  icon: StageIcon
  steps: StageStep[]
}

export const stages: StageDef[] = [
  {
    key: 'script',
    label: '剧本创作',
    summary: '六区主线：从入口到定稿',
    icon: 'script',
    steps: [
      { key: 'task', label: '创作任务', hint: '总览、待办与下一步' },
      { key: 'idea', label: '故事构思', hint: '灵感、题材与卖点' },
      { key: 'story', label: '故事方案', hint: '背景、主线与结局' },
      { key: 'cast', label: '人物设计', hint: '档案、动机与关系' },
      { key: 'plot', label: '剧情设计', hint: '事件、反转与高潮' },
      { key: 'state', label: '剧情状态', hint: '集次之间的连续性' },
      { key: 'episode', label: '分集规划', hint: '每集目标与悬念' },
      { key: 'script', label: '分集剧本', hint: '场次、动作与对白' },
      { key: 'review', label: '剧本审核', hint: '单集与全剧检查' },
      { key: 'deliver', label: '剧本定稿', hint: '正式版本与交接' },
    ],
  },
  {
    key: 'assets',
    label: '素材设定',
    summary: '角色、场景与参考',
    icon: 'cast',
    steps: [
      { key: 'cast', label: '角色档案', hint: '外观、服装与一致性' },
      { key: 'scene', label: '场景与道具', hint: '空间、陈设与禁用项' },
      { key: 'ref', label: '参考素材', hint: '参考图与授权状态' },
    ],
  },
  {
    key: 'storyboard',
    label: '分镜设计',
    summary: '景别、机位与运镜',
    icon: 'storyboard',
    steps: [
      { key: 'shots', label: '镜头清单', hint: '按场次排布全部镜头' },
      { key: 'prop', label: '镜头属性', hint: '选中镜头的画面与声音' },
      { key: 'param', label: '生成参数', hint: '模型、时长与参考组合' },
    ],
  },
  {
    key: 'video',
    label: '视频生成',
    summary: '任务、候选与重试',
    icon: 'video',
    steps: [
      { key: 'queue', label: '任务队列', hint: '按状态查看生成进度' },
      { key: 'takes', label: '候选版本', hint: '逐镜头的候选与选中' },
      { key: 'retry', label: '失败与重试', hint: '失败原因与重试上限' },
    ],
  },
  {
    key: 'voice',
    label: '配音与音效',
    summary: '对白、音色与混音',
    icon: 'voice',
    steps: [
      { key: 'dialogue', label: '对白配音', hint: '文本、情绪与音频' },
      { key: 'timbre', label: '音色档案', hint: '音色、语速与授权' },
      { key: 'mix', label: '配乐与字幕', hint: '音乐、音效与字幕版本' },
    ],
  },
  {
    key: 'cut',
    label: '剪辑与合成',
    summary: '片段、轨道与质检',
    icon: 'cut',
    steps: [
      { key: 'clips', label: '片段顺序', hint: '按镜头顺序铺排' },
      { key: 'tracks', label: '轨道与混音', hint: '四条轨道的对齐情况' },
      { key: 'subtitle', label: '字幕与质检', hint: '字幕、混音与质检项' },
      { key: 'output', label: '输出交付', hint: '输出参数与交付门禁' },
    ],
  },
  {
    key: 'delivery',
    label: '预览与导出',
    summary: '整集预览与交付',
    icon: 'download',
    steps: [
      { key: 'preview', label: '整集预览', hint: '九比十六连续播放' },
      { key: 'export', label: '导出队列', hint: '待导出集与输出规格' },
      { key: 'checks', label: '校验清单', hint: '画幅、时长与质检结论' },
    ],
  },
]

export function stageOf(key: StageKey): StageDef {
  return stages.find((item) => item.key === key) ?? stages[0]
}

/** 左侧剧本导航的六个工作区；内部步骤只作为工作区里的二级页签。 */
export type ScriptNavKey = 'entry' | 'story' | 'episode' | 'script' | 'review' | 'deliver'

export interface ScriptNavGroup {
  key: ScriptNavKey
  label: string
  hint: string
  defaultStep: string
  steps: string[]
}

export const scriptNavGroups: ScriptNavGroup[] = [
  { key: 'entry', label: '创作入口', hint: '方式、进度与下一步', defaultStep: 'task', steps: ['task'] },
  { key: 'story', label: '故事创作', hint: '构思、方案、人物与剧情', defaultStep: 'story', steps: ['idea', 'story', 'cast', 'plot', 'state'] },
  { key: 'episode', label: '分集规划', hint: '每集目标与悬念', defaultStep: 'episode', steps: ['episode'] },
  { key: 'script', label: '分集剧本', hint: '场次、动作与对白', defaultStep: 'script', steps: ['script'] },
  { key: 'review', label: '剧本审核', hint: '单集与全剧检查', defaultStep: 'review', steps: ['review'] },
  { key: 'deliver', label: '剧本定稿', hint: '正式版本与交接', defaultStep: 'deliver', steps: ['deliver'] },
]

export function scriptNavGroupOf(step: string): ScriptNavGroup {
  return scriptNavGroups.find((group) => group.steps.includes(step)) ?? scriptNavGroups[0]
}

/** 故事创作工作区里的五个内容页签。 */
export const storyCreationSteps = ['idea', 'story', 'cast', 'plot', 'state']

/** 六种创作方式：只决定进入十步主线的起点，已有内容全部保留。 */
export type CreationEntryKey = 'idea' | 'story' | 'script' | 'ip' | 'template' | 'ai'

/** 入口流程的完成判定，全部从项目现有数据推导，不额外存进度。 */
export type CreationFlowDoneKey =
  | 'brief'
  | 'directions'
  | 'chosen'
  | 'template'
  | 'cast'
  | 'plot'
  | 'episodes'
  | 'script'
  | 'review'
  | 'scriptReady'

export interface CreationFlowStep {
  key: string
  label: string
  desc: string
  target: string
  doneKey: CreationFlowDoneKey
}

export interface CreationEntry {
  key: CreationEntryKey
  label: string
  badge: string
  note: string
  startStep: string
  icon: 'idea' | 'story' | 'script' | 'cast' | 'episodes' | 'plot'
  flow: CreationFlowStep[]
}

export const creationEntries: CreationEntry[] = [
  {
    key: 'idea',
    label: '从创意开始',
    badge: '灵感起笔',
    note: '适合只有一句话、一个灵感、一个人物或一个故事脑洞的用户',
    startStep: 'idea',
    icon: 'idea',
    flow: [
      { key: 'idea-analysis', label: '创意分析', desc: '拆解一句话灵感里的人物、冲突、情绪与题材边界', target: 'idea', doneKey: 'brief' },
      { key: 'idea-directions', label: '故事方向探索', desc: '生成多个可成立的故事方向，比较差异与风险', target: 'idea', doneKey: 'directions' },
      { key: 'idea-concept', label: '核心概念提炼', desc: '锁定一句话故事、核心卖点与开场钩子', target: 'story', doneKey: 'chosen' },
    ],
  },
  {
    key: 'story',
    label: '从故事开始',
    badge: '已有梗概',
    note: '适合已经拥有故事梗概、小说片段、真实事件或其他故事内容的用户',
    startStep: 'story',
    icon: 'story',
    flow: [
      { key: 'story-parse', label: '解析原始故事', desc: '提取人物、事件、时间线与关键场景', target: 'story', doneKey: 'brief' },
      { key: 'story-adapt', label: '形成短剧改编方案', desc: '确定集数体量、钩子密度与改编边界', target: 'story', doneKey: 'chosen' },
      { key: 'story-episodes', label: '建立分集框架', desc: '把主线拆成可写的分集目标与结尾悬念', target: 'episode', doneKey: 'episodes' },
    ],
  },
  {
    key: 'script',
    label: '从已有剧本开始',
    badge: '续写优化',
    note: '适合已经拥有完整剧本或部分剧本的用户',
    startStep: 'script',
    icon: 'script',
    flow: [
      { key: 'script-parse', label: '分析现有剧本结构', desc: '识别集、场、人物与对白，建立剧本结构', target: 'script', doneKey: 'script' },
      { key: 'script-quality', label: '内容质量诊断', desc: '检查节奏、冲突、对白与场次功能', target: 'review', doneKey: 'review' },
      { key: 'script-gap', label: '定位待完善部分', desc: '把诊断意见转成可续写、可返工的清单', target: 'review', doneKey: 'review' },
      { key: 'script-rewrite', label: '续写与优化', desc: '在分集剧本里补写场次并校对台词', target: 'script', doneKey: 'scriptReady' },
    ],
  },
  {
    key: 'ip',
    label: '从小说或改编开始',
    badge: '版权改编',
    note: '适合拥有成熟小说、原创作品或系列故事的用户',
    startStep: 'story',
    icon: 'cast',
    flow: [
      { key: 'ip-parse', label: '原著解析', desc: '拆解章节结构、世界观、主线与关键事件', target: 'story', doneKey: 'brief' },
      { key: 'ip-cast', label: '人物提取', desc: '整理核心人物、关系、动机与成长弧线', target: 'cast', doneKey: 'cast' },
      { key: 'ip-plot', label: '剧情梳理', desc: '按场次重组事件顺序、反转与收束', target: 'plot', doneKey: 'plot' },
      { key: 'ip-plan', label: '短剧改编规划', desc: '确定集数、单集钩子与改编授权边界', target: 'episode', doneKey: 'episodes' },
    ],
  },
  {
    key: 'template',
    label: '从创作模板开始',
    badge: '结构起步',
    note: '适合希望快速开始创作、需要成熟结构骨架的用户',
    startStep: 'story',
    icon: 'episodes',
    flow: [
      { key: 'template-select', label: '选择题材模板', desc: '从逆袭、悬疑、甜宠等结构中选择一个起点', target: 'story', doneKey: 'template' },
      { key: 'template-frame', label: '形成初始故事框架', desc: '按模板补齐背景、主线、冲突与结局', target: 'story', doneKey: 'chosen' },
      { key: 'template-cast', label: '建立初始人物与冲突', desc: '按结构需要配置主角、对手与关系张力', target: 'cast', doneKey: 'cast' },
      { key: 'template-plan', label: '进入分集规划', desc: '沿模板节奏拆出每集目标与结尾悬念', target: 'episode', doneKey: 'episodes' },
    ],
  },
  {
    key: 'ai',
    label: '智能从零构思',
    badge: '类型起笔',
    note: '适合暂时没有明确创意、只知道自己想做什么类型的用户',
    startStep: 'idea',
    icon: 'plot',
    flow: [
      { key: 'ai-preference', label: '设定创作偏好', desc: '选题材、受众、情绪强度与创作禁区', target: 'idea', doneKey: 'brief' },
      { key: 'ai-proposal', label: '智能提出创意方案', desc: '按偏好给出多套差异化创意与故事概念', target: 'idea', doneKey: 'directions' },
      { key: 'ai-choose', label: '选择创意方向', desc: '比较卖点与风险，选定一个方向继续', target: 'story', doneKey: 'chosen' },
      { key: 'ai-unified', label: '进入统一创作流程', desc: '从故事方案接入人物、剧情、分集与剧本', target: 'episode', doneKey: 'episodes' },
    ],
  },
]

export const creationTemplates = [
  { key: 'revenge', label: '逆袭复仇', note: '低谷开局 · 三段反转 · 身份揭底' },
  { key: 'family', label: '豪门恩怨', note: '继承争夺 · 亲缘背叛 · 公开对峙' },
  { key: 'urban', label: '都市情感', note: '重逢误会 · 现实压力 · 双向救赎' },
  { key: 'mystery', label: '悬疑反转', note: '旧案重启 · 双时间线 · 证词矛盾' },
  { key: 'palace', label: '古装权谋', note: '朝堂站队 · 利益交换 · 局中局' },
  { key: 'sweet', label: '甜宠爱情', note: '契约关系 · 日常撒糖 · 身份反差' },
  { key: 'ethics', label: '家庭伦理', note: '代际冲突 · 秘密抚养 · 和解收束' },
]

export function creationEntryOf(key: string): CreationEntry {
  return creationEntries.find((item) => item.key === key) ?? creationEntries[0]
}


/** 资源面板的五个页签。 */
export type ResourceTab = 'cast' | 'scene' | 'asset' | 'ai' | 'prop'
export const resourceTabs: Array<{ key: ResourceTab; label: string }> = [
  { key: 'cast', label: '角色' },
  { key: 'scene', label: '场景' },
  { key: 'asset', label: '素材' },
  { key: 'ai', label: 'AI 参数' },
  { key: 'prop', label: '属性' },
]

/** 右侧 AI 参数面板的四个可调项，作用于本集生成任务。 */
export interface AiParams {
  model: string
  ratio: string
  maxDuration: number
  consistency: number
}

/** “6 秒”“92 秒（草稿）”这类文案统一换算成秒，解析失败按 5 秒兜底。 */
export function secondsOf(value: unknown, fallback = 5): number {
  const match = String(value ?? '').match(/(\d+(?:\.\d+)?)\s*秒/)
  if (match) return Number(match[1]) || fallback
  const plain = Number(value)
  return Number.isFinite(plain) && plain > 0 ? plain : fallback
}

/** 秒 → 时间码，沿用剪辑习惯的“分:秒”。 */
export function timecode(seconds: number): string {
  const total = Math.max(0, Math.round(seconds))
  const mm = String(Math.floor(total / 60)).padStart(2, '0')
  const ss = String(total % 60).padStart(2, '0')
  return `${mm}:${ss}`
}

export function statusTone(status: unknown): 'ok' | 'warn' | 'danger' | 'info' | 'muted' {
  const text = String(status ?? '')
  if (/通过|已确认|已对齐|已输出|成功|正式|启用|已完成/.test(text)) return 'ok'
  if (/执行中|编辑中|生成中|排队|待生成|待检|待补|待审|草稿/.test(text)) return 'info'
  if (/失败|异常|阻断|返工|超时|待修复/.test(text)) return 'danger'
  if (/待处理|暂停|待替换|待定|过期|待命/.test(text)) return 'warn'
  return 'muted'
}

/** 一集的镜头按 order 排序后顺序排布，得到时间线片段的起止。 */
export interface ShotClip {
  id: string
  shot: Row
  start: number
  duration: number
  end: number
  label: string
}

export function buildShotClips(shots: Row[]): ShotClip[] {
  let cursor = 0
  return [...shots]
    .sort((a, b) => Number(a.order ?? a.no ?? 0) - Number(b.order ?? b.no ?? 0))
    .map((shot) => {
      const duration = secondsOf(shot.duration)
      const clip: ShotClip = {
        id: String(shot.id ?? `SH-${shot.no}`),
        shot,
        start: cursor,
        duration,
        end: cursor + duration,
        label: String(shot.no ?? '—'),
      }
      cursor += duration
      return clip
    })
}

export interface AudioClip extends Row {
  start: number
  duration: number
}

/** 对白/配乐/字幕没有时间轴字段，按“占整集比例”铺开，避免与真实剪辑数据混淆。 */
export function layOutAudio(rows: Row[], total: number, minimum = 2): AudioClip[] {
  if (!rows.length || total <= 0) return []
  const step = total / rows.length
  return rows.map((row, index) => ({
    ...row,
    start: Math.round(index * step * 10) / 10,
    duration: Math.max(minimum, Math.round(step * 10) / 10),
  }))
}
