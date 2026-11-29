/**
 * 剧本创作工作台的领域模型。
 *
 * 一份创作文档贯穿六个创作阶段：故事构思 → 故事方案 → 人物与剧情 → 分集规划 →
 * 分集剧本 → 审核定稿。页面只读写这份文档，阶段完成度、审核结论与定稿门禁都由
 * 文档内容推导，不额外维护第二套状态。
 */

export type ModuleKey =
  | 'task'
  | 'idea'
  | 'story'
  | 'cast'
  | 'plot'
  | 'state'
  | 'episode'
  | 'script'
  | 'review'
  | 'deliver'
  | 'manage'

export type StageKey = 'entry' | 'story' | 'cast' | 'plot' | 'state' | 'episode' | 'script' | 'review' | 'deliver'

export type EntryKey = 'idea' | 'story' | 'script' | 'ip' | 'template' | 'ai'

export interface ModuleDef {
  key: ModuleKey
  label: string
  hint: string
  icon:
    | 'workbench'
    | 'idea'
    | 'story'
    | 'cast'
    | 'plot'
    | 'state'
    | 'episodes'
    | 'script'
    | 'review'
    | 'deliver'
    | 'history'
  group: string
}

export interface StageDef {
  key: StageKey
  label: string
  module: ModuleKey
  desc: string
}

export interface EntryDef {
  key: EntryKey
  label: string
  badge: string
  audience: string
  inputs: string
  outputs: string
  icon: ModuleDef['icon']
}

export interface WorkMeta {
  id: string
  title: string
  genre: string
  audience: string
  ratio: string
  duration: string
  episodeCount: number
  entry: EntryKey
  entryLabel: string
  entryAt: string
  updatedAt: string
  locked: boolean
  handoff: '未开始' | '待交接' | '已交接'
  ipNote: string
}

export interface Direction {
  id: string
  title: string
  logline: string
  angle: string
  risk: string
  score: number
}

export interface IdeaDoc {
  inspiration: string
  theme: string
  genre: string
  audience: string
  sellingPoint: string
  positioning: string
  tone: string[]
  directions: Direction[]
}

export interface Beat {
  id: string
  act: string
  title: string
  summary: string
  turn: string
}

export interface StoryDoc {
  logline: string
  background: string
  worldview: string
  conflict: string
  mainline: string
  synopsis: string
  ending: string
  theme: string
  beats: Beat[]
}

export interface ArcStep {
  stage: string
  ep: string
  change: string
}

export interface Relation {
  to: string
  kind: string
  tension: string
}

export interface CastMember {
  id: string
  name: string
  role: string
  age: number
  identity: string
  persona: string[]
  want: string
  obstacle: string
  secret: string
  background: string
  arc: ArcStep[]
  relations: Relation[]
  conflict: string
  color: string
  status: '已确认' | '待确认'
}

export interface Thread {
  id: string
  kind: '主线' | '支线'
  title: string
  summary: string
  eps: string
  status: string
}

export interface PlotEvent {
  id: string
  ep: number
  act: string
  title: string
  type: '铺垫' | '冲突' | '反转' | '转折' | '高潮' | '收束'
  impact: string
}

export interface PlotDoc {
  premise: string
  threads: Thread[]
  events: PlotEvent[]
  reversals: Array<{ id: string; ep: number; title: string; truth: string; plant: string }>
  climax: string
}

export interface ContinuityState {
  id: string
  target: string
  targetType: '人物' | '道具' | '场景' | '环境'
  change: string
  from: string
  to: string
  ep: number
  scene: string
  note: string
  risk?: string
}

export interface EpisodePlan {
  no: number
  title: string
  goal: string
  conflict: string
  events: string[]
  change: string
  cliffhanger: string
  hookType: string
  status: '未开始' | '已规划' | '已写' | '待审' | '已审'
}

export interface SceneLine {
  id: string
  who: string
  line: string
  emotion: string
}

export interface Scene {
  id: string
  ep: number
  no: number
  slug: string
  location: string
  time: string
  cast: string[]
  states: string[]
  action: string
  lines: SceneLine[]
  transition: string
  ending: string
  status: '草稿' | '已完稿' | '待审' | '已审'
  duration: number
}

export interface ReviewIssue {
  id: string
  dim: string
  level: '高' | '中' | '低'
  where: string
  desc: string
  fix: string
}

export interface ReviewDim {
  key: string
  label: string
  score: number
  note: string
}

export interface ReviewRecord {
  id: string
  scope: 'episode' | 'series'
  ep?: number
  at: string
  status: '通过' | '待修改' | '进行中'
  score: number
  dims: ReviewDim[]
  issues: ReviewIssue[]
}

export interface Version {
  id: string
  label: string
  at: string
  by: string
  kind: '自动保存' | '手动保存' | '审核快照' | '定稿锁定'
  note: string
  size: string
  current: boolean
  snapshot?: string
}

export interface LogEntry {
  id: string
  at: string
  kind: '编辑' | '智能生成' | '版本' | '审核' | '恢复'
  actor: string
  target: string
  summary: string
}

export interface AiRecord {
  id: string
  at: string
  skill: string
  prompt: string
  target: string
  adopted: boolean
  summary: string
}

export interface CandidateDiff {
  before: string
  after: string
}

export interface Candidate {
  id: string
  skill: string
  title: string
  target: string
  content: string
  suggestion: string
  ep?: number
  sceneId?: string
  applyField?: 'episode.cliffhanger' | 'scene.action' | 'idea.sellingPoint' | 'story.synopsis' | 'review.note'
  applyValue?: string
  diff?: CandidateDiff
  status: '待处理' | '已采纳' | '已驳回'
  createdAt: string
}

export interface StudioDoc {
  work: WorkMeta
  idea: IdeaDoc
  story: StoryDoc
  cast: CastMember[]
  plot: PlotDoc
  statuses: ContinuityState[]
  episodes: EpisodePlan[]
  scenes: Scene[]
  reviews: ReviewRecord[]
  versions: Version[]
  logs: LogEntry[]
  aiRecords: AiRecord[]
}

export interface StageProgress {
  key: StageKey
  label: string
  module: ModuleKey
  desc: string
  percent: number
  note: string
}

export interface PendingItem {
  id: string
  title: string
  module: ModuleKey
  note: string
  level: '高' | '中' | '低'
}

export interface NextAction {
  id: string
  title: string
  reason: string
  module: ModuleKey
  action: string
  percent: number
}

export interface FinalizeGate {
  key: string
  label: string
  passed: boolean
  note: string
}

export const MODULES: ModuleDef[] = [
  { key: 'task', label: '创作任务', hint: '进度与下一步', icon: 'workbench', group: '总览' },
  { key: 'idea', label: '故事构思', hint: '灵感与卖点', icon: 'idea', group: '创作准备' },
  { key: 'story', label: '故事方案', hint: '背景与主线', icon: 'story', group: '创作准备' },
  { key: 'cast', label: '人物设计', hint: '档案与关系', icon: 'cast', group: '故事构建' },
  { key: 'plot', label: '剧情设计', hint: '事件与反转', icon: 'plot', group: '故事构建' },
  { key: 'state', label: '剧情状态', hint: '集次连续性', icon: 'state', group: '故事构建' },
  { key: 'episode', label: '分集规划', hint: '16 集目标', icon: 'episodes', group: '剧本写作' },
  { key: 'script', label: '分集剧本', hint: '场次与对白', icon: 'script', group: '剧本写作' },
  { key: 'review', label: '剧本审核', hint: '八维检查', icon: 'review', group: '审核交付' },
  { key: 'deliver', label: '定稿交付', hint: '版本与交接', icon: 'deliver', group: '审核交付' },
  { key: 'manage', label: '创作管理', hint: '版本与轨迹', icon: 'history', group: '记录' },
]

export const STAGES: StageDef[] = [
  { key: 'entry', label: '创作启动', module: 'idea', desc: '入口与创意基础' },
  { key: 'story', label: '故事方案', module: 'story', desc: '背景、主线与结局' },
  { key: 'cast', label: '人物体系', module: 'cast', desc: '档案、动机与关系' },
  { key: 'plot', label: '剧情设计', module: 'plot', desc: '事件、反转与高潮' },
  { key: 'state', label: '剧情状态', module: 'state', desc: '集次连续性设定' },
  { key: 'episode', label: '分集规划', module: 'episode', desc: '每集目标与悬念' },
  { key: 'script', label: '分集剧本', module: 'script', desc: '场次、动作与对白' },
  { key: 'review', label: '剧本审核', module: 'review', desc: '单集与全剧检查' },
  { key: 'deliver', label: '定稿交付', module: 'deliver', desc: '正式版本与交接' },
]

export const ENTRIES: EntryDef[] = [
  {
    key: 'idea',
    label: '从创意开始',
    badge: '推荐新手',
    audience: '只有零散灵感，还没有故事骨架',
    inputs: '一段文字创意，可附参考作品',
    outputs: '创意分析、核心概念、发展方向、初步故事方案',
    icon: 'idea',
  },
  {
    key: 'story',
    label: '从故事开始',
    badge: '有梗概或真实事件',
    audience: '已有故事梗概、小说片段、真实事件',
    inputs: '文本、Word、PDF 导入',
    outputs: '要素提取、结构诊断、改编方案、初步人物与剧情',
    icon: 'story',
  },
  {
    key: 'script',
    label: '从已有剧本开始',
    badge: '续写与优化',
    audience: '已有部分或完整剧本，需要诊断与续写',
    inputs: '剧本文档或结构化数据导入',
    outputs: '剧本解析、质量诊断、优化建议、后续创作计划',
    icon: 'script',
  },
  {
    key: 'ip',
    label: '从小说或IP开始',
    badge: '版权改编',
    audience: '拥有版权文学作品或成熟 IP',
    inputs: '原著章节、授权信息',
    outputs: 'IP 分析、改编策略、故事架构、短剧改编方案',
    icon: 'cast',
  },
  {
    key: 'template',
    label: '从创作模板开始',
    badge: '快速启动',
    audience: '需要结构框架，快速进入写作',
    inputs: '模板选择：逆袭复仇、豪门恩怨、悬疑反转等',
    outputs: '结构框架、初始人物设定、剧情结构草案',
    icon: 'episodes',
  },
  {
    key: 'ai',
    label: '智能从零构思',
    badge: '没有明确创意',
    audience: '只知道自己想做什么类型',
    inputs: '创作偏好：题材、受众、情绪强度',
    outputs: '多套差异化创意提案、故事概念、推荐方向',
    icon: 'plot',
  },
]

export const MODULE_LABEL: Record<ModuleKey, string> = MODULES.reduce(
  (map, item) => ({ ...map, [item.key]: item.label }),
  {} as Record<ModuleKey, string>,
)

export const TEMPLATES = [
  { key: 'revenge', label: '逆袭复仇', note: '低谷开局 · 三段反转 · 身份揭底' },
  { key: 'family', label: '豪门恩怨', note: '继承争夺 · 亲缘背叛 · 公开对峙' },
  { key: 'urban', label: '都市情感', note: '重逢误会 · 现实压力 · 双向救赎' },
  { key: 'mystery', label: '悬疑反转', note: '旧案重启 · 双时间线 · 证词矛盾' },
  { key: 'palace', label: '古装权谋', note: '朝堂站队 · 利益交换 · 局中局' },
  { key: 'sweet', label: '甜宠爱情', note: '契约关系 · 日常撒糖 · 身份反差' },
  { key: 'ethics', label: '家庭伦理', note: '代际冲突 · 秘密抚养 · 和解收束' },
]
