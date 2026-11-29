/**
 * 创作阶段推导：阶段百分比、待办、下一步推荐、审核评分与定稿门禁全部由创作文档计算。
 * 页面不维护第二套进度状态，任何字段改动都会立刻反映到顶部进度与左侧导航。
 */
import type {
  ContinuityState,
  EntryKey,
  EpisodePlan,
  FinalizeGate,
  NextAction,
  PendingItem,
  ReviewDim,
  ReviewIssue,
  ReviewRecord,
  Scene,
  StageProgress,
  StudioDoc,
} from './types'
import { STAGES } from './types'

function filled(value: string | undefined | null): boolean {
  return Boolean(value && value.trim())
}

function ratio(parts: boolean[]): number {
  if (!parts.length) return 0
  return Math.round((parts.filter(Boolean).length / parts.length) * 100)
}

function clamp(value: number, min = 0, max = 100): number {
  return Math.min(max, Math.max(min, Math.round(value)))
}

export function scenesOfEpisode(doc: StudioDoc, ep: number): Scene[] {
  return doc.scenes.filter((scene) => scene.ep === ep)
}

export function episodeReview(doc: StudioDoc, ep: number): ReviewRecord | undefined {
  return doc.reviews.find((review) => review.scope === 'episode' && review.ep === ep)
}

export function seriesReview(doc: StudioDoc): ReviewRecord | undefined {
  return doc.reviews.find((review) => review.scope === 'series')
}

export function episodeStatus(doc: StudioDoc, episode: EpisodePlan): EpisodePlan['status'] {
  const review = episodeReview(doc, episode.no)
  if (review?.status === '通过') return '已审'
  if (review) return '待审'
  if (scenesOfEpisode(doc, episode.no).length) return '已写'
  if (episode.goal) return '已规划'
  return '未开始'
}

export function stageProgress(doc: StudioDoc): StageProgress[] {
  const total = doc.work.episodeCount || doc.episodes.length
  const reviewed = doc.reviews.filter((review) => review.scope === 'episode' && review.status === '通过').length
  const seriesPassed = seriesReview(doc)?.status === '通过'
  const written = doc.episodes.filter((episode) => scenesOfEpisode(doc, episode.no).length > 0).length
  const scenes = doc.scenes.length
  const targetScenes = Math.max(1, total * 2.5)
  const riskyStates = doc.statuses.filter((state) => state.risk).length

  const percents: Record<string, { percent: number; note: string }> = {
    entry: {
      percent: ratio([
        filled(doc.idea.inspiration),
        filled(doc.idea.theme),
        filled(doc.idea.genre),
        filled(doc.idea.audience),
        filled(doc.idea.sellingPoint),
        filled(doc.idea.positioning),
      ]),
      note: `${doc.idea.directions.length} 个拓展方向，${doc.idea.tone.length} 条基调`,
    },
    story: {
      percent: ratio([
        filled(doc.story.logline),
        filled(doc.story.background),
        filled(doc.story.worldview),
        filled(doc.story.conflict),
        filled(doc.story.mainline),
        filled(doc.story.synopsis),
        filled(doc.story.ending),
        filled(doc.story.theme),
        doc.story.beats.length >= 3,
      ]),
      note: `${doc.story.beats.length} 个幕节点`,
    },
    cast: {
      percent: ratio(
        doc.cast.map(
          (member) =>
            filled(member.want) &&
            filled(member.obstacle) &&
            filled(member.secret) &&
            member.arc.length >= 2 &&
            member.relations.length >= 1,
        ),
      ),
      note: `${doc.cast.length} 人，关系 ${doc.cast.reduce((sum, member) => sum + member.relations.length, 0)} 条`,
    },
    plot: {
      percent: ratio([
        doc.plot.threads.filter((thread) => thread.kind === '主线').length >= 1,
        doc.plot.threads.filter((thread) => thread.kind === '支线').length >= 2,
        doc.plot.events.length >= 12,
        doc.plot.reversals.length >= 2,
        filled(doc.plot.climax),
      ]),
      note: `${doc.plot.threads.length} 条剧情线，${doc.plot.events.length} 个关键事件`,
    },
    state: {
      percent: clamp(100 - riskyStates * 12),
      note: `${doc.statuses.length} 条状态${riskyStates ? `，${riskyStates} 处冲突` : '，无冲突'}`,
    },
    episode: {
      percent: ratio(doc.episodes.map((episode) => filled(episode.goal) && filled(episode.conflict) && filled(episode.cliffhanger))),
      note: `${doc.episodes.length} 集目标与悬念`,
    },
    script: {
      percent: clamp((scenes / targetScenes) * 100),
      note: `${scenes} 场 / ${written} 集有稿`,
    },
    review: {
      percent: clamp((reviewed / Math.max(1, total)) * 80 + (seriesPassed ? 20 : 0)),
      note: `单集通过 ${reviewed}/${total}${seriesPassed ? '，全剧已通过' : '，全剧未审核'}`,
    },
    deliver: {
      percent: doc.work.locked ? 100 : doc.work.handoff === '待交接' ? 60 : 0,
      note: doc.work.locked ? '正式版本已锁定' : doc.work.handoff === '待交接' ? '已生成交接单，待确认' : '未生成正式版本',
    },
  }

  return STAGES.map((stage) => ({
    ...stage,
    percent: percents[stage.key]?.percent ?? 0,
    note: percents[stage.key]?.note ?? '',
  }))
}

export function overallPercent(doc: StudioDoc): number {
  const stages = stageProgress(doc)
  return clamp(stages.reduce((sum, stage) => sum + stage.percent, 0) / Math.max(1, stages.length))
}

export function currentStage(doc: StudioDoc): StageProgress {
  const stages = stageProgress(doc)
  return stages.find((stage) => stage.percent < 100) ?? stages[stages.length - 1]
}

export function pendingItems(doc: StudioDoc): PendingItem[] {
  const items: PendingItem[] = []
  const total = doc.work.episodeCount || doc.episodes.length
  const risky = doc.statuses.find((state) => state.risk)
  if (risky) {
    items.push({
      id: 'state-risk',
      title: `${risky.target}：${risky.risk}`,
      module: 'state',
      note: `第 ${risky.ep} 集 · ${risky.scene} 的状态与后文写法冲突`,
      level: '高',
    })
  }

  const revised = doc.reviews.find((review) => review.scope === 'episode' && review.status === '待修改')
  if (revised?.ep) {
    items.push({
      id: 'review-fix',
      title: `第 ${revised.ep} 集审核有 ${revised.issues.length} 项待修改`,
      module: 'review',
      note: revised.issues[0]?.desc ?? '按审核意见修订后重新提交',
      level: '中',
    })
  }

  const unreviewed = doc.episodes.filter((episode) => !episodeReview(doc, episode.no)).length
  if (unreviewed) {
    items.push({
      id: 'review-rest',
      title: `${unreviewed} 集尚未发起审核`,
      module: 'review',
      note: '可先单集审核，也可在剧本写完后发起全剧审核',
      level: '中',
    })
  }

  if (!seriesReview(doc)) {
    items.push({
      id: 'review-series',
      title: '全剧审核尚未发起',
      module: 'review',
      note: `已通过 ${doc.reviews.filter((review) => review.scope === 'episode' && review.status === '通过').length}/${total} 集，建议先补齐单集`,
      level: '中',
    })
  }

  const shortEpisodes = doc.episodes.filter((episode) => scenesOfEpisode(doc, episode.no).length < 2)
  if (shortEpisodes.length) {
    items.push({
      id: 'script-short',
      title: `第 ${shortEpisodes[0].no} 集只有 ${scenesOfEpisode(doc, shortEpisodes[0].no).length} 场`,
      module: 'script',
      note: `${shortEpisodes.length} 集场次偏少，90 秒单集建议 2–4 场`,
      level: '低',
    })
  }

  if (!doc.work.locked) {
    items.push({
      id: 'deliver',
      title: '正式剧本版本尚未定稿',
      module: 'deliver',
      note: '全剧审核通过后可锁定正式版本并生成交接单',
      level: '低',
    })
  }

  return items.slice(0, 5)
}

export function nextActions(doc: StudioDoc): NextAction[] {
  const total = doc.work.episodeCount || doc.episodes.length
  const revised = doc.reviews.find((review) => review.scope === 'episode' && review.status === '待修改')
  const risky = doc.statuses.find((state) => state.risk)
  const pendingReview = doc.episodes.find((episode) => !episodeReview(doc, episode.no))
  const shortEpisode = doc.episodes.find((episode) => scenesOfEpisode(doc, episode.no).length < 2)

  const actions: NextAction[] = []
  if (revised?.ep) {
    actions.push({
      id: 'fix-review',
      title: `按审核意见修订第 ${revised.ep} 集`,
      reason: `${revised.issues.length} 项待修改，其中「${revised.issues[0]?.dim ?? '结构'}」影响后续集数`,
      module: 'review',
      action: '查看审核意见',
      percent: 86,
    })
  }
  if (risky) {
    actions.push({
      id: 'fix-state',
      title: `补录第 ${risky.ep} 集「${risky.target}」`,
      reason: risky.risk ?? '状态与后文写法不一致',
      module: 'state',
      action: '去补状态',
      percent: 74,
    })
  }
  if (pendingReview) {
    actions.push({
      id: 'review-next',
      title: `发起第 ${pendingReview.no} 集审核`,
      reason: '单集剧本已完稿，可先做八维检查再进入全剧审核',
      module: 'review',
      action: '去审核',
      percent: 58,
    })
  }
  if (shortEpisode) {
    actions.push({
      id: 'script-next',
      title: `补写第 ${shortEpisode.no} 集的第 2 场`,
      reason: '当前只有一场，冲突升级没有落点',
      module: 'script',
      action: '继续写',
      percent: 46,
    })
  }
  actions.push({
    id: 'series-review',
    title: '发起全剧审核',
    reason: `全剧 ${total} 集的结构、动机与状态一致性一次查完`,
    module: 'review',
    action: '发起全剧审核',
    percent: 34,
  })
  if (!doc.work.locked) {
    actions.push({
      id: 'finalize',
      title: '定稿并生成生产需求',
      reason: '全剧审核通过后，人物、场景、道具与服装需求可直接交接',
      module: 'deliver',
      action: '查看定稿门禁',
      percent: 12,
    })
  }
  return actions.slice(0, 3)
}

function issueFromState(state: ContinuityState): ReviewIssue {
  return {
    id: `RF-${state.id}`,
    dim: '人物状态一致性',
    level: '高',
    where: `第 ${state.ep} 集 · ${state.scene}`,
    desc: state.risk ?? `${state.target}的状态与后文不一致`,
    fix: `回到第 ${state.ep} 集 ${state.scene} 改写动作或补一条状态变更，保持「${state.to}」延续到后续集数。`,
  }
}

export function buildReview(doc: StudioDoc, scope: 'episode' | 'series', ep?: number): ReviewRecord {
  const total = doc.work.episodeCount || doc.episodes.length
  const targetEpisodes = scope === 'episode' && ep ? doc.episodes.filter((item) => item.no === ep) : doc.episodes
  const targetScenes = scope === 'episode' && ep ? scenesOfEpisode(doc, ep) : doc.scenes
  const avgLines = targetScenes.length
    ? targetScenes.reduce((sum, scene) => sum + scene.lines.length, 0) / targetScenes.length
    : 0
  const avgScenes = targetEpisodes.length
    ? targetEpisodes.reduce((sum, item) => sum + scenesOfEpisode(doc, item.no).length, 0) / targetEpisodes.length
    : 0
  const stateRisks = doc.statuses.filter((state) => state.risk && (scope === 'series' || state.ep === ep))
  const incomplete = targetEpisodes.filter((item) => !filled(item.cliffhanger))

  const castReady = doc.cast.filter((member) => filled(member.want) && filled(member.obstacle)).length
  const dims: ReviewDim[] = [
    {
      key: 'logic',
      label: '故事逻辑',
      score: clamp(ratio([filled(doc.story.logline), filled(doc.story.mainline), filled(doc.story.ending), filled(doc.story.conflict)])),
      note: '主线因果与结局闭环',
    },
    {
      key: 'motive',
      label: '人物动机',
      score: clamp((castReady / Math.max(1, doc.cast.length)) * 100),
      note: `${castReady}/${doc.cast.length} 人的想要与阻力都已写明`,
    },
    {
      key: 'coherence',
      label: '剧情连贯性',
      score: clamp(60 + (doc.plot.events.length / Math.max(1, total)) * 4),
      note: `${doc.plot.events.length} 个关键事件覆盖 ${doc.plot.threads.length} 条线`,
    },
    {
      key: 'continuity',
      label: '人物状态一致性',
      score: clamp(100 - stateRisks.length * 18),
      note: stateRisks.length ? `${stateRisks.length} 处状态与后文冲突` : '状态变更均关联集次',
    },
    {
      key: 'structure',
      label: '分集结构',
      score: ratio(targetEpisodes.map((item) => filled(item.goal) && filled(item.conflict) && item.events.length >= 2)),
      note: '每集目标、冲突与关键事件',
    },
    {
      key: 'dialogue',
      label: '对白质量',
      score: clamp(52 + Math.min(6, avgLines) * 7),
      note: `平均每场 ${avgLines.toFixed(1)} 句对白`,
    },
    {
      key: 'rhythm',
      label: '节奏把控',
      score: clamp(46 + Math.min(4, avgScenes) * 11),
      note: `平均每集 ${avgScenes.toFixed(1)} 场，单场 90 秒内可演`,
    },
    {
      key: 'hook',
      label: '结尾悬念',
      score: ratio(targetEpisodes.map((item) => filled(item.cliffhanger))),
      note: incomplete.length ? `${incomplete.length} 集缺结尾钩子` : '每集都有结尾钩子',
    },
  ]

  const issues: ReviewIssue[] = []
  for (const state of stateRisks) issues.push(issueFromState(state))
  for (const episode of incomplete.slice(0, 2)) {
    issues.push({
      id: `RF-HOOK-${episode.no}`,
      dim: '结尾悬念',
      level: '中',
      where: `第 ${episode.no} 集结尾`,
      desc: '缺少可延续到下一集的钩子，观众没有追看理由。',
      fix: '把本集最后一个信息点前移到冲突位，用一句未说完的话收尾。',
    })
  }
  for (const scene of targetScenes.filter((item) => item.lines.length < 3).slice(0, 2)) {
    issues.push({
      id: `RF-LINE-${scene.id}`,
      dim: '对白质量',
      level: '中',
      where: `第 ${scene.ep} 集 · ${scene.no} 场`,
      desc: '对白偏功能化，人物只在交代信息，没有暴露态度。',
      fix: '给每句对白加一个潜台词，至少让一个人物答非所问。',
    })
  }

  const score = Math.round(dims.reduce((sum, dim) => sum + dim.score, 0) / dims.length)
  const blocking = issues.some((issue) => issue.level === '高')
  const status: ReviewRecord['status'] = blocking || score < 80 ? '待修改' : '通过'
  const now = new Date()
  const at = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`

  const suffix = scope === 'series' ? 'ALL' : `E${String(ep).padStart(2, '0')}`
  return {
    id: `RV-${suffix}-${String(now.getTime()).slice(-4)}`,
    scope,
    ep: scope === 'episode' ? ep : undefined,
    at,
    status,
    score,
    dims,
    issues,
  }
}

export function finalizeGate(doc: StudioDoc): { items: FinalizeGate[]; ready: boolean } {
  const total = doc.work.episodeCount || doc.episodes.length
  const written = doc.episodes.filter((episode) => scenesOfEpisode(doc, episode.no).length > 0).length
  const reviewed = doc.reviews.filter((review) => review.scope === 'episode' && review.status === '通过').length
  const series = seriesReview(doc)
  const risky = doc.statuses.filter((state) => state.risk).length

  const items: FinalizeGate[] = [
    {
      key: 'script',
      label: '分集剧本全部有稿',
      passed: written >= total,
      note: `${written}/${total} 集有场次`,
    },
    {
      key: 'episode-review',
      label: '单集审核全部通过',
      passed: reviewed >= total,
      note: `${reviewed}/${total} 集通过`,
    },
    {
      key: 'series-review',
      label: '全剧审核已通过',
      passed: series?.status === '通过',
      note: series ? (series.status === '通过' ? `综合 ${series.score} 分` : `${series.issues.length} 项待修改`) : '尚未发起',
    },
    {
      key: 'continuity',
      label: '连续性无高危冲突',
      passed: risky === 0,
      note: risky ? `${risky} 处状态冲突` : '人物、道具、场景状态一致',
    },
    {
      key: 'version',
      label: '正式版本已锁定',
      passed: doc.work.locked,
      note: doc.work.locked ? '正式版本已锁定' : '定稿后自动生成',
    },
  ]
  // 「正式版本已锁定」是定稿动作的结果，不能反过来阻断定稿，故不参与 ready 判定。
  return { items, ready: items.filter((item) => item.key !== 'version').every((item) => item.passed) }
}

export function entryMissing(doc: StudioDoc, entry: EntryKey): string[] {
  const missing: string[] = []
  if (!filled(doc.story.synopsis)) missing.push('故事梗概')
  if (!doc.cast.length) missing.push('人物档案')
  if (!filled(doc.plot.climax)) missing.push('高潮与结局')
  if (!doc.episodes.length) missing.push('分集规划')
  if (!doc.scenes.length) missing.push('分集剧本')
  if (entry === 'script' && !doc.scenes.length) missing.push('可续写的剧本结构')
  if (entry === 'ip' && !filled(doc.work.ipNote)) missing.push('授权约束记录')
  if (entry === 'story' && !filled(doc.story.background)) missing.push('原始故事解析')
  if (entry === 'idea' && !filled(doc.idea.sellingPoint)) missing.push('核心卖点')
  if (entry === 'template' && !doc.story.beats.length) missing.push('结构框架')
  if (entry === 'ai' && !doc.idea.directions.length) missing.push('差异化创意提案')
  return missing
}
