/** 创作工作台共用类型与换算：顶部阶段、左侧流程步骤与两侧面板都从这里取口径。 */
import type { Row } from '../../../services/types.ts'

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
  /** 对应项目阶段链的段键：素材设定与分镜设计同属导演规划，导出覆盖质检与终审交付。 */
  projectStages: string[]
  steps: StageStep[]
}

export const stages: StageDef[] = [
  {
    key: 'script',
    label: '剧本创作',
    summary: '六区主线：从入口到定稿',
    projectStages: ['script'],
    icon: 'script',
    steps: [
      { key: 'task', label: '创作首页', hint: '总览、待办与下一步' },
      { key: 'idea', label: '故事概述', hint: '一句话、主题与卖点' },
      { key: 'story', label: '故事主线', hint: '背景、主线与结局' },
      { key: 'cast', label: '人物体系', hint: '档案、动机与关系' },
      { key: 'relations', label: '人物关系', hint: '关系类型与变化时间' },
      { key: 'plot', label: '关键事件', hint: '事件、反转与高潮' },
      { key: 'ending', label: '结局', hint: '收束、回扣与余味' },
      { key: 'state', label: '创作规划', hint: '集数、节奏与连续性' },
      { key: 'episode', label: '分集规划', hint: '每集目标与悬念' },
      { key: 'script', label: '分集剧本', hint: '场次、动作与对白' },
      { key: 'review', label: '剧本审核', hint: '单集与全剧检查' },
      { key: 'deliver', label: '剧本定稿', hint: '正式版本与定稿记录' },
    ],
  },
  {
    key: 'assets',
    label: '素材设定',
    summary: '角色、场景与参考',
    projectStages: ['plan'],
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
    projectStages: ['plan'],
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
    projectStages: ['video'],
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
    projectStages: ['audio'],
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
    projectStages: ['post'],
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
    projectStages: ['qc', 'delivery'],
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

/** 左侧剧本导航的六个工作区；故事创作内部只做内容分区，不另开页面。 */
export type ScriptNavKey = 'home' | 'story' | 'episode' | 'script' | 'review' | 'deliver'

export interface ScriptNavGroup {
  key: ScriptNavKey
  label: string
  hint: string
  defaultStep: string
  steps: string[]
}

export const scriptNavGroups: ScriptNavGroup[] = [
  { key: 'home', label: '创作首页', hint: '作品概览、进度与下一步', defaultStep: 'task', steps: ['task'] },
  { key: 'story', label: '故事创作', hint: '概述、人物、事件与规划', defaultStep: 'idea', steps: ['idea', 'story', 'cast', 'relations', 'plot', 'ending', 'state'] },
  { key: 'episode', label: '分集规划', hint: '每集目标与悬念', defaultStep: 'episode', steps: ['episode'] },
  { key: 'script', label: '分集剧本', hint: '场次、动作与对白', defaultStep: 'script', steps: ['script'] },
  { key: 'review', label: '剧本审核', hint: '全剧与单集问题', defaultStep: 'review', steps: ['review'] },
  { key: 'deliver', label: '剧本定稿', hint: '正式版本与定稿记录', defaultStep: 'deliver', steps: ['deliver'] },
]

export function scriptNavGroupOf(step: string): ScriptNavGroup {
  return scriptNavGroups.find((group) => group.steps.includes(step)) ?? scriptNavGroups[0]
}

/** 故事创作在同一个工作区里按内容分区，不再把每个要素拆成独立步骤。 */
export const storyCreationSteps = ['idea', 'story', 'cast', 'relations', 'plot', 'ending', 'state']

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

