import type { Row } from '../../../services/types.ts'
import { readStoryRelations } from './domain/contracts'
import { readScriptDoc } from './domain/episode-script'
import { isStandardStage, readEpisodeBoard, timelineConflicts } from './domain/episode-plan'
import { buildReviewIssues, openIssueCount, reviewedEpisodeSet, writtenEpisodeSet } from './review'

/**
 * 区级状态。
 *
 * `review` 是这一轮补的一档：内容都写齐了、只差用户点「确认」。以前这种区也算 partial，
 * 于是「故事七页签全成稿」和「0/6 个工作区已完成」同时出现在页面上，看着像坏掉了。
 */
export type AuditState = 'done' | 'review' | 'partial' | 'empty'

export interface AuditCheck {
  label: string
  done: boolean
  /** 标记「要点按钮确认」的条目：缺它不代表内容没写，代表还没人拍板。 */
  confirm?: boolean
}

export interface AuditItem {
  key: string
  label: string
  target: string
  state: AuditState
  score: number
  total: number
  missing: string[]
  /** 缺失项里属于「等你确认」的那几条。 */
  awaiting: string[]
  action: string
}

export interface FlowAudit {
  items: AuditItem[]
  score: number
  total: number
  percent: number
  next?: AuditItem
  blocking: number
  /** 内容写齐、只差确认的区数。 */
  awaiting: number
  /** 内容已备（含已定稿）的区数，用来解释「为什么 0/6」。 */
  contentReady: number
}

export interface StepAudit {
  key: string
  state: AuditState
  score: number
  total: number
  missing: string[]
}

/**
 * 故事创作二级页签的状态。
 *
 * 这一层不能拿六区的 key 去查：六区里的 `story` 指「故事创作」整块，页签里的 `story`
 * 指「故事主线」，重名会让主线的状态看起来对、其余页签永远停在「待开始」。
 * 所以按页签自己能看到的字段单独判，右栏生成的故事方案也算数。
 */
export function auditStorySteps(input: {
  project?: Row
  content: Record<string, Record<string, string>>
  characters: Row[]
}): Record<string, StepAudit> {
  const story = input.content.story ?? {}
  const idea = input.content.idea ?? {}
  const cast = input.characters
  const castIdentified = cast.filter(
    (row) => present(row.role) || present(input.content[`cast.${row.id}`]?.identity),
  ).length
  const castMotivated = cast.filter(
    (row) => present(row.goal) || present(input.content[`cast.${row.id}`]?.motivation),
  ).length
  const eventCount = lines(story.events)
  // 关系判据看关系表本身：手工录入与模型写入都会落到同一份结构里，
  // 不再拿「人物补充里有没有关系说明」代替。
  const relations = readStoryRelations(input.content)
  const relationsDetailed = relations.some((row) => present(row.type) && present(row.change))

  const groups: Record<string, AuditCheck[]> = {
    idea: [
      { label: '一句话故事', done: present(story.oneLine ?? idea.selling) },
      { label: '故事梗概', done: present(story.synopsis ?? story.background) },
      { label: '故事主题', done: present(story.theme ?? idea.theme) },
    ],
    story: [
      { label: '故事背景', done: present(story.background) },
      { label: '故事主线', done: present(story.mainline) },
      { label: '核心冲突', done: present(story.conflict) },
    ],
    cast: [
      { label: '主要人物不少于两人', done: cast.length >= 2 },
      { label: '人物身份', done: cast.length > 0 && castIdentified >= Math.min(2, cast.length) },
      { label: '人物目标', done: cast.length > 0 && castMotivated >= Math.min(2, cast.length) },
    ],
    relations: [
      { label: '人物关系', done: relations.length > 0 },
      { label: '关系有类型与变化', done: relationsDetailed },
    ],
    plot: [
      { label: '已写关键事件', done: eventCount >= 1 },
      { label: '关键事件不少于两件', done: eventCount >= 2 },
    ],
    ending: [{ label: '结局方向', done: present(story.ending) }],
    state: [
      { label: '目标集数', done: present(story.targetEpisodes ?? input.project?.episodes) },
      { label: '单集时长', done: present(story.targetDuration ?? input.project?.duration) },
    ],
  }

  const result: Record<string, StepAudit> = {}
  for (const [key, checks] of Object.entries(groups)) {
    const score = checks.filter((check) => check.done).length
    result[key] = {
      key,
      score,
      total: checks.length,
      state: score === 0 ? 'empty' : score === checks.length ? 'done' : 'partial',
      missing: checks.filter((check) => !check.done).map((check) => check.label),
    }
  }
  return result
}

interface AuditInput {
  project?: Row
  entry: string
  briefs: Row[]
  creativePlans: Row[]
  characters: Row[]
  episodeRows: Row[]
  states: Row[]
  reviews: Row[]
  shots: Row[]
  script?: Row
  content: Record<string, Record<string, string>>
  ep: number
}

function item(key: string, label: string, target: string, checks: AuditCheck[], action = '去处理'): AuditItem {
  const score = checks.filter((check) => check.done).length
  const total = checks.length
  const open = checks.filter((check) => !check.done)
  const missing = open.map((check) => check.label)
  const awaiting = open.filter((check) => check.confirm).map((check) => check.label)
  // 只剩确认项时不算「待完善」：内容没缺，缺的是拍板。
  const state: AuditState =
    score === 0 ? 'empty' : open.length === 0 ? 'done' : awaiting.length === open.length ? 'review' : 'partial'
  return { key, label, target, state, score, total, missing, awaiting, action }
}

function present(value: unknown): boolean {
  return String(value ?? '').trim().length > 0
}

function lines(value: unknown): number {
  return String(value ?? '')
    .split(/\n|；|;/)
    .map((row) => row.trim())
    .filter(Boolean).length
}

/**
 * 剧本创作六区的统一完成度。
 * 左侧导航、创作首页、后续建议与定稿门禁全部读这一套口径；不再按十个页签另算。
 */
export function auditScriptFlow(input: AuditInput): FlowAudit {
  const episodes = input.episodeRows
  const totalEpisodes = Math.max(1, Number(input.project?.episodes ?? episodes.length ?? 1))
  const story = input.content.story ?? {}
  const idea = input.content.idea ?? {}
  const total = totalEpisodes
  const written = writtenEpisodeSet({ episodes, content: input.content })
  /**
   * 后端剧本记录常常只在首集建过一次，场次与台词数会落后于工作区正文。
   * 完成度按两处取大：正文已写出来的场次与对白，不能被一张旧汇总行判成「没有台词」。
   */
  const docTotals = written.reduce(
    (sum, no) => {
      const doc = readScriptDoc(input.content, no)
      sum.scenes += doc.scenes.length
      sum.dialogue += doc.scenes.reduce(
        (count, scene) => count + scene.blocks.filter((block) => block.type === 'dialogue').length,
        0,
      )
      return sum
    },
    { scenes: 0, dialogue: 0 },
  )
  const scriptScenes = Math.max(Number(input.script?.scenes ?? 0), docTotals.scenes)
  const scriptDialogue = Math.max(Number(input.script?.lines ?? 0), docTotals.dialogue)
  const reviewed = reviewedEpisodeSet(input.reviews, total, input.content)
  const issues = buildReviewIssues({
    project: input.project,
    content: input.content,
    episodes,
    shots: input.shots,
    states: input.states,
    reviews: input.reviews,
    characters: input.characters,
    totalEpisodes: total,
  })
  const openIssues = openIssueCount(issues)
  const severeOpen = openIssueCount(issues, '严重')
  const board = readEpisodeBoard(input.content, episodes, episodes.length || Number(input.project?.episodes ?? 0))
  const boardTarget = Math.max(board.length, Number(input.content['episode.board']?.targetCount ?? totalEpisodes))
  const boardFields = board.filter((row) =>
    [row.title, row.goal, row.conflict, row.events, row.characters, row.development, row.result, row.hook].every(present),
  ).length
  /**
   * 集纲按「核心四项」判完整：每集有集名、目标、冲突、事件就能支撑写正文。
   * 人物、推进结果、发展、结尾悬念这四项常要写正文时才补，原来八项全齐才算过，
   * 二十集里只要一集缺悬念，整块集纲就挂在待完善，人得回头补一排空字段才能往下走。
   */
  const boardCore = board.filter((row) => [row.title, row.goal, row.conflict, row.events].every(present))
  const boardCoreMissing = board.filter((row) => !boardCore.includes(row)).map((row) => String(row.no))
  const boardCoreLabel = boardCoreMissing.length
    ? `每集核心四项齐备（${boardCore.length}/${board.length} 集；缺第 ${boardCoreMissing.slice(0, 3).join('、')} 集${boardCoreMissing.length > 3 ? ` 等 ${boardCoreMissing.length} 集` : ''}）`
    : `每集核心四项齐备（${board.length} 集；八项全齐 ${boardFields} 集）`
  const boardCoreDone = board.length > 0 && boardCore.length === board.length
  const boardStages = new Set(board.map((row) => row.stage).filter((stage) => isStandardStage(stage)))
  const stageGoal = Math.min(5, board.length)
  const boardStageOff = board.filter((row) => !isStandardStage(row.stage)).map((row) => String(row.no))
  const boardStageLabel = boardStageOff.length
    ? `全剧结构覆盖（${boardStages.size} 阶段；第 ${boardStageOff.slice(0, 3).join('、')} 集阶段名不在七段内）`
    : `全剧结构覆盖（${boardStages.size} 阶段）`
  const boardEnding = [...boardStages].some((stage) => stage.includes('最终结局'))
  const boardConflicts = timelineConflicts(board)
  const episodeConfirmed = present(input.content['episode.confirm']?.confirmed)
  const cast = input.characters.slice(0, 3)
  const relations = lines(story.relations)
  // 人物的动机与成长按「核心人物齐备」判：前三位里至少两位同时写清动机与成长就算过。
  // 以前要求三位逐个齐备，常出现「剧本都写完了，故事区还卡在待完善」，缺口其实在配角。
  const castReady = cast.filter((person) => {
    const extra = input.content[`cast.${person.id}`] ?? {}
    return present(extra.motivation) && present(extra.growth)
  })
  const castPending = cast.filter((person) => !castReady.includes(person))
  const castPendingNames = castPending.map((person) => String(person.name ?? '人物'))
  const castDetailLabel = castPendingNames.length
    ? `核心人物动机与成长（${castReady.length}/${cast.length} 人齐备；缺 ${castPendingNames.join('、')}）`
    : `核心人物动机与成长（${cast.length} 人齐备）`
  const castDetailDone = cast.length > 0 && castReady.length >= Math.min(2, cast.length)

  const items: AuditItem[] = [
    item(
      'home',
      '创作首页',
      'task',
      [
        { label: '作品名称', done: present(input.project?.name) },
        { label: '题材与受众', done: present(input.project?.genre) && present(input.project?.audience) },
        { label: '集数与单集时长', done: Number(input.project?.episodes ?? 0) > 0 && present(input.project?.duration) },
        { label: '创作限制', done: present(input.project?.constraints) },
        { label: '已选择创作入口', done: input.entry === 'idea' || input.entry === 'import' },
        { label: '已有创作简报或一句话创意', done: input.briefs.length > 0 || present(idea.premise) },
      ],
    ),
    item(
      'story',
      '故事创作',
      'story',
      [
        { label: '一句话故事', done: present(story.oneLine ?? idea.selling) },
        { label: '故事梗概', done: present(story.synopsis ?? story.background) },
        { label: '故事主题', done: present(story.theme ?? idea.theme) },
        { label: '故事背景', done: present(story.background) },
        { label: '故事主线', done: present(story.mainline) },
        { label: '核心冲突', done: present(story.conflict) },
        { label: '结局方向', done: present(story.ending) },
        { label: '关键事件不少于两件', done: lines(story.events) >= 2 },
        { label: '故事方案已由用户确认', done: present(input.content['story.confirm']?.confirmed), confirm: true },
        {
          label: `核心人物至少两人（当前 ${input.characters.length} 人）`,
          done: input.characters.length >= 2,
        },
        { label: '人物关系已建立', done: relations > 0 },
        { label: castDetailLabel, done: castDetailDone },
        {
          label: `创作规划的目标集数与时长`,
          done: present(story.targetEpisodes ?? input.project?.episodes) && present(story.targetDuration ?? input.project?.duration),
        },
      ],
      '按模板起草',
    ),
    item(
      'episode',
      '分集规划',
      'episode',
      [
        { label: `目标集数明确（${board.length}/${boardTarget}）`, done: board.length > 0 && board.length === boardTarget },
        { label: boardCoreLabel, done: boardCoreDone },
        { label: boardStageLabel, done: board.length > 0 && boardStages.size >= stageGoal && boardEnding },
        { label: `时间线无冲突（${boardConflicts.length} 条）`, done: board.length > 0 && boardConflicts.length === 0 },
        { label: '分集大纲已由用户确认', done: episodeConfirmed, confirm: true },
      ],
      '按模板起草',
    ),
    item(
      'script',
      '分集剧本',
      'script',
      [
        { label: '分集规划已确认', done: episodeConfirmed },
        { label: `已写正文集数（${written.length}/${total}）`, done: written.length >= total },
        { label: '已有正式剧本版本', done: Boolean(input.script) },
        { label: `台词与场次非空（${scriptScenes} 场 / ${scriptDialogue} 段台词）`, done: scriptScenes > 0 && scriptDialogue > 0 },
      ],
    ),
    item(
      'review',
      '剧本审核',
      'review',
      [
        { label: `审核覆盖（${reviewed.length}/${total} 集）`, done: reviewed.length >= total },
        // 后端审核记录可能为空：项目还在草稿时后端不落审核，本机轮次就是唯一有效结论。
        { label: '至少一次有效审核通过', done: reviewed.length > 0 },
        { label: `严重问题已处理（待处理 ${severeOpen} 条）`, done: severeOpen === 0 },
        { label: `全部问题处理记录（待处理 ${openIssues} 条）`, done: openIssues === 0 },
      ],
    ),
    item(
      'deliver',
      '剧本定稿',
      'deliver',
      [
        { label: '剧本正文覆盖全剧', done: written.length >= total },
        { label: '全剧审核已覆盖', done: reviewed.length >= total },
        { label: '没有待处理严重问题', done: severeOpen === 0 },
        // 锁定是确认定稿的结果；后端未回写 locked 时，已确认定稿同样算锁定，不能反过来卡住定稿区。
        {
          label: '正式版本已锁定',
          done: input.script?.locked === true || present(input.content['final.confirm']?.confirmed),
        },
        { label: '用户已确认定稿', done: present(input.content['final.confirm']?.confirmed), confirm: true },
        // 生产需求交接不在这一区重复计：定稿页已有独立的交接门禁（六类需求齐备才可交接），
        // 两处都算会让「剧本已定稿、只差下游备料」的项目永远显示没完成。
      ],
    ),
  ]

  const score = items.reduce((sum, row) => sum + row.score, 0)
  const checkTotal = items.reduce((sum, row) => sum + row.total, 0)
  const percent = Math.round(items.reduce((sum, row) => sum + (row.score / row.total), 0) * (100 / items.length))
  const next = items.find((row) => row.state !== 'done')
  const blocking = items.filter((row) => row.state === 'empty').length
  // 「内容已备」把待确认算进去：用户要能看懂为什么页签全成稿、进度却还是个位数。
  const awaiting = items.filter((row) => row.state === 'review').length
  const contentReady = items.filter((row) => row.state === 'done' || row.state === 'review').length

  return { items, score, total: checkTotal, percent, next, blocking, awaiting, contentReady }
}
