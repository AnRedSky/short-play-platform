/**
 * 剧本工作台的三类门禁：审核提交、定稿确认与生产交接。
 * 页面只能读取结果，不允许各自复制一套判断，后续新增检查也集中在这里。
 */
import type { ReviewIssue } from '../review'
import type { ProductionNeedGroup, StoryPlan } from './contracts'

export interface GateCheck {
  key: string
  label: string
  ok: boolean
  note: string
}

export interface GateResult {
  ok: boolean
  checks: GateCheck[]
  blockers: string[]
}

export interface ReviewGateInput {
  story: StoryPlan
  characterCount: number
  totalEpisodes: number
  writtenCount: number
  issues: ReviewIssue[]
}

export interface StoryGateInput {
  story: StoryPlan
  characterCount: number
  relationCount: number
  eventCount: number
}

export interface FinalGateInput {
  hasScript: boolean
  totalEpisodes: number
  writtenCount: number
  reviewedCount: number
  severeOpen: number
  locked: boolean
}

export interface HandoffGateInput {
  hasScript: boolean
  finalConfirmed: string
  needs: ProductionNeedGroup[]
  requiredKeys?: string[]
}

const STORY_FIELDS: Array<{ key: keyof StoryPlan; label: string }> = [
  { key: 'oneLine', label: '一句话故事' },
  { key: 'synopsis', label: '故事梗概' },
  { key: 'theme', label: '故事主题' },
  { key: 'background', label: '故事背景' },
  { key: 'mainline', label: '故事主线' },
  { key: 'conflict', label: '核心矛盾' },
  { key: 'ending', label: '结局方向' },
]

function summarize(checks: GateCheck[]): GateResult {
  const blockers = checks.filter((check) => !check.ok).map((check) => `${check.label}：${check.note}`)
  return { ok: blockers.length === 0, checks, blockers }
}

/** 故事方案七项里还缺哪几项：故事门禁、审核门禁与分集规划门禁共用这一份口径。 */
export function missingStoryFields(story: StoryPlan): string[] {
  return STORY_FIELDS.filter((field) => !story[field.key]).map((field) => field.label)
}

/** 故事方案确认门禁：字段、人物、关系与关键事件都要能支撑后续分集。 */
export function checkStoryGate(input: StoryGateInput): GateResult {
  const missingStory = missingStoryFields(input.story)
  return summarize([
    {
      key: 'story',
      label: '故事字段完整',
      ok: missingStory.length === 0,
      note: missingStory.length ? `缺少${missingStory.join('、')}` : '七项故事字段已齐备',
    },
    {
      key: 'cast',
      label: '核心人物建立',
      ok: input.characterCount >= 2,
      note: `${input.characterCount} 个核心人物`,
    },
    {
      key: 'relations',
      label: '人物关系可追踪',
      ok: input.relationCount > 0,
      note: input.relationCount ? `${input.relationCount} 条关系` : '尚未建立人物关系',
    },
    {
      key: 'events',
      label: '关键事件支撑主线',
      ok: input.eventCount >= 2,
      note: `${input.eventCount} 件关键事件`,
    },
  ])
}

/** 审核提交门禁：结构完整、人物可审、全剧有正文、严重问题已处理。 */
export function checkReviewGate(input: ReviewGateInput): GateResult {
  const missingStory = missingStoryFields(input.story)
  const openSevere = input.issues.filter((issue) => issue.level === '严重' && issue.handle === '待处理').length
  return summarize([
    {
      key: 'story',
      label: '故事方案完整',
      ok: missingStory.length === 0,
      note: missingStory.length ? `缺少${missingStory.join('、')}` : '七项故事字段已齐备',
    },
    {
      key: 'cast',
      label: '人物与关系可审',
      ok: input.characterCount >= 2 && Boolean(input.story.relations),
      note: input.characterCount < 2 ? `仅 ${input.characterCount} 个核心人物` : input.story.relations ? `${input.characterCount} 人已建档，关系已填写` : `${input.characterCount} 人已建档，关系待补`,
    },
    {
      key: 'written',
      label: '全剧正文覆盖',
      ok: input.totalEpisodes > 0 && input.writtenCount >= input.totalEpisodes,
      note: `${input.writtenCount}/${input.totalEpisodes} 集已有正文`,
    },
    {
      key: 'severe',
      label: '严重问题处理',
      ok: openSevere === 0,
      note: openSevere ? `待处理 ${openSevere} 条` : '严重问题已全部处理',
    },
  ])
}

/** 定稿门禁：正式版本、正文、审核、严重问题与锁定状态同时满足。 */
export function checkFinalGate(input: FinalGateInput): GateResult {
  return summarize([
    {
      key: 'script',
      label: '正式剧本版本',
      ok: input.hasScript,
      note: input.hasScript ? '已建立正式剧本记录' : '未建立正式剧本',
    },
    {
      key: 'written',
      label: '全剧正文覆盖',
      ok: input.totalEpisodes > 0 && input.writtenCount >= input.totalEpisodes,
      note: `${input.writtenCount}/${input.totalEpisodes} 集已写正文`,
    },
    {
      key: 'reviewed',
      label: '全剧审核覆盖',
      ok: input.totalEpisodes > 0 && input.reviewedCount >= input.totalEpisodes,
      note: `${input.reviewedCount}/${input.totalEpisodes} 集有效审核`,
    },
    {
      key: 'severe',
      label: '严重问题处理',
      ok: input.severeOpen === 0,
      note: input.severeOpen ? `待处理 ${input.severeOpen} 条` : '全部严重问题已处理',
    },
    {
      key: 'locked',
      label: '锁定为下游基准',
      ok: input.locked,
      note: input.locked ? '已锁定' : '未锁定',
    },
  ])
}

/** 交接门禁：必须先定稿，且约定范围的生产需求均已有内容。 */
export function checkHandoffGate(input: HandoffGateInput): GateResult {
  const requiredKeys = input.requiredKeys ?? ['人物', '场景', '道具', '服装', '声音', '视觉']
  const missing = requiredKeys.filter((key) => {
    const group = input.needs.find((need) => need.key === key)
    return !group || group.items.filter((item) => item.trim()).length === 0
  })
  const pending = requiredKeys
    .map((key) => ({ key, count: input.needs.find((need) => need.key === key)?.pending ?? 0 }))
    .filter((row) => row.count > 0)
  return summarize([
    {
      key: 'final',
      label: '定稿已确认',
      ok: Boolean(input.finalConfirmed),
      note: input.finalConfirmed || '尚未确认定稿',
    },
    {
      key: 'script',
      label: '正式剧本存在',
      ok: input.hasScript,
      note: input.hasScript ? '正式剧本已建立' : '未建立正式剧本',
    },
    {
      key: 'needs',
      label: '生产需求齐备',
      ok: missing.length === 0 && pending.length === 0,
      note: missing.length
        ? `缺少${missing.join('、')}需求`
        : pending.length
          ? `${pending.map((row) => `${row.key} ${row.count} 条`).join('、')}待补，补齐后才能交接`
          : `${requiredKeys.length} 类需求已提取`,
    },
  ])
}
