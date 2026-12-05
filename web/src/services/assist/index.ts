import { http } from '../../api/client'
import { projectRef } from '../projects/registry'

/**
 * 工作区一键生成：模型清单与按钮任务都以后端为准。
 *
 * 页面不保存模型档案副本，也不在本地判断「能不能用」——清单接口只回可跑通的
 * 文本模型，页面照单渲染，避免设置页改了路由而右栏还停在旧列表。
 */
export interface AssistModel {
  profile: string
  providerCode: string
  providerName: string
  modelId: string
  label: string
  capability: string
  primary: boolean
  backup: boolean
  license: string
  price: string
  timeoutSeconds: number
}

export interface AssistTaskDef {
  task: string
  label: string
  hint: string
  /** 按钮归属阶段：script 在剧本阶段出现，story 在故事阶段出现。 */
  stage?: string
}

/** 登记在册但不会出现在下拉里的档案，附带原因：能力不对口、已停用或供应商未验证。 */
export interface AssistExcludedModel {
  profile: string
  modelId: string
  capability: string
  capabilityLabel: string
  reason: string
}

export interface AssistModels {
  models: AssistModel[]
  /** 不出现的档案与原因，页面上直接说明，避免被当成「模型丢了」。 */
  excluded: AssistExcludedModel[]
  defaultProfile: string
  routeVersion: number | null
  routeUpdatedAt: string
  tasks: AssistTaskDef[]
  hint: string
}

export interface AssistCastProfile {
  name: string
  identity?: string
  personality?: string
  goal?: string
}

export interface AssistSceneDigest {
  title: string
  summary?: string
}

/** 已有集纲摘要：接着往后排，不把上一段已经解决的冲突再写一遍。 */
export interface AssistPlanDigest {
  no: string
  title?: string
  goal?: string
}

export interface AssistGenerateInput {
  projectName?: string
  genre?: string
  logline?: string
  /** 故事方案梗概与主题：没有它们，重新生成会换一个题材。 */
  synopsis?: string
  theme?: string
  /** 用户在工作区写的一句话灵感。 */
  premise?: string
  /** 故事主线与结局：写关键事件时要顺着已有的骨架，不另起一套。 */
  background?: string
  mainline?: string
  conflict?: string
  ending?: string
  /** 已有关键事件，避免重复生成同一批。 */
  events?: string[]
  /** 已有关系，再生成时接着排，不把上一版整体抹掉。 */
  relations?: AssistRelation[]
  /** 已有创作规划：集数、时长与整体节奏，重新生成时按它对齐。 */
  targetEpisodes?: string
  targetDuration?: string
  pace?: string
  /** 创作规划的人物发展与阶段节点，排分集大纲时按它落节点。 */
  castArc?: string
  nodes?: string
  /** 分集大纲按区间排：从第几集起、一次几集，目标集数是硬边界。 */
  planFrom?: number
  planCount?: number
  existingPlans?: AssistPlanDigest[]
  style?: string
  characters?: string[]
  /** 主要人物的身份、性格与目标，只给名字模型就得自己编。 */
  castProfiles?: AssistCastProfile[]
  /** 本集其他场次的标题与一句概述，避免跳场与重复。 */
  episodeScenes?: AssistSceneDigest[]
  episodeNo?: number
  episodeTitle?: string
  episodeGoal?: string
  episodeHook?: string
  sceneTitle?: string
  sceneLocation?: string
  sceneTime?: string
  sceneSpace?: string
  sceneGoal?: string
  existingText?: string
  instruction?: string
}

/** 内容块类型与工作台正文编辑器保持一致，落库时不需要再做映射。 */
export type AssistBlockType = 'action' | 'dialogue' | 'behavior' | 'narration' | 'transition'

export interface AssistBlock {
  type: AssistBlockType
  speaker: string
  text: string
}

export interface AssistScene {
  title: string
  summary: string
  space: string
  location: string
  time: string
  chars: string[]
}

export interface AssistCastMember {
  name: string
  identity: string
  personality: string
  goal: string
}

export interface AssistStructured {
  blocks?: AssistBlock[]
  scenes?: AssistScene[]
  summary?: string
  beats?: string[]
  /** 故事方案三项，story_outline 任务返回。 */
  logline?: string
  synopsis?: string
  theme?: string
  /** 人物小传，cast_bios 任务返回。 */
  characters?: AssistCastMember[]
  /** 故事主线四项，story_breakdown 任务返回。 */
  background?: string
  mainline?: string
  conflict?: string
  ending?: string
  /** 关键事件，story_events 任务返回，按时间顺序。 */
  events?: string[]
  /** 人物关系，story_relations 任务返回。 */
  relations?: AssistRelation[]
  /** 创作规划，story_plan 任务返回：集数与时长为字符串，节奏与节点为整句。 */
  targetEpisodes?: string
  targetDuration?: string
  pace?: string
  castArc?: string
  nodes?: string
  /** 分集大纲，episode_plans 任务返回：一次 3 到 8 集，按集次顺序。 */
  episodes?: AssistEpisodePlanRow[]
}

/** 一集大纲：八项字段与分集规划板一致，写入后可直接参与确认校验。 */
export interface AssistEpisodePlanRow {
  no: number
  title: string
  stage: string
  goal: string
  conflict: string
  events: string
  characters: string
  development: string
  result: string
  hook: string
}

/** 一条人物关系：甲乙、关系类型、起始集次与变化节点，与工作区关系表字段一致。 */
export interface AssistRelation {
  from: string
  to: string
  type: string
  startEp: string
  change: string
}

export interface AssistResult {
  taskId: string
  task: string
  taskLabel: string
  status: string
  model: {
    profile: string
    providerCode: string
    providerName: string
    modelId: string
    label: string
    primary: boolean
  }
  text: string
  structured: AssistStructured | null
  warnings: string[]
  usage: AssistUsage | null
  latencyMs: number
  error: null
}

export interface AssistUsage {
  unit: string
  quantity: number
  amount: number
  currency: string
  source: string
}

export interface AssistSubmission {
  taskId: string
  task: string
  taskLabel: string
  status: string
  model: AssistResult['model']
  submittedAt: string
}

export interface AssistGeneratePayload {
  task: string
  profile: string
  input: AssistGenerateInput
  temperature?: number
}

export const assistApi = {
  models: (project: string) => http.get<AssistModels>(`/projects/${projectRef(project)}/assist/models`),
  /** 提交即返回任务号：真正的模型调用在响应之后跑，页面拿任务号轮询。 */
  submit: (project: string, payload: AssistGeneratePayload, idempotencyKey: string) =>
    http.post<AssistSubmission>(`/projects/${projectRef(project)}/assist/generate`, payload, {
      'Idempotency-Key': idempotencyKey,
    }),
  task: (project: string, taskId: string) =>
    http.get<AssistResult>(`/projects/${projectRef(project)}/assist/tasks/${encodeURIComponent(taskId)}`),
  /** 停止等待：取消后任务不再产出结果。 */
  cancel: (project: string, taskId: string) =>
    http.post<{ taskId: string; status: string }>(
      `/projects/${projectRef(project)}/assist/tasks/${encodeURIComponent(taskId)}/cancel`,
      {},
    ),
}
