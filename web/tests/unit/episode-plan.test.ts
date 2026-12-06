import { describe, expect, it } from 'vitest'
import {
  checkEpisodePlanGate,
  episodePlanProgress,
  generateEpisodePlan,
  mergePlan,
  readEpisodeBoard,
  reorderPlan,
  resizeEpisodePlan,
  splitPlan,
  timelineConflicts,
  type EpisodePlanItem,
} from '../../src/views/workspace/create/domain/episode-plan'

const story = {
  oneLine: '一句话',
  synopsis: '梗概',
  theme: '主题',
  background: '背景',
  mainline: '林默追查旧信，周岚试图掩盖真相。',
  conflict: '真相与稳定对立。',
  ending: '两人公开对峙后各自承担代价。',
  relations: '林默 → 周岚：旧友',
}

function basePlan(total = 24): EpisodePlanItem[] {
  return generateEpisodePlan({
    total,
    story,
    titles: Array.from({ length: total }, (_, index) => `第 ${index + 1} 集`),
    characters: ['林默', '周岚', '陈叔'],
  })
}

describe('分集规划领域逻辑', () => {
  it('生成全剧结构并覆盖开端到结局', () => {
    const plan = basePlan(24)
    expect(plan).toHaveLength(24)
    expect(plan[0].stage).toContain('故事开端')
    expect(plan.at(-1)?.stage).toContain('最终结局')
    expect(new Set(plan.map((row) => row.stage)).size).toBeGreaterThanOrEqual(5)
    expect(plan.every((row) => row.title && row.goal && row.events && row.hook)).toBe(true)
  })

  it('目标集数可在 24 与 25 之间往返，并重新编号', () => {
    const plan = basePlan(24)
    const grown = resizeEpisodePlan(plan, 25)
    expect(grown.items).toHaveLength(25)
    expect(grown.added).toBe(1)
    expect(grown.items.at(-1)?.no).toBe(25)

    const back = resizeEpisodePlan(grown.items, 24)
    expect(back.items).toHaveLength(24)
    expect(back.removed).toBe(1)
    expect(back.items.at(-1)?.no).toBe(24)
  })

  it('拆集生成两集并保留来源场次，合并后恢复总集数', () => {
    const plan = basePlan(24)
    const split = splitPlan(plan, 11)
    expect(split.items).toHaveLength(25)
    expect(split.items[11].title).toContain('（上）')
    expect(split.items[12].title).toContain('（下）')
    expect(split.items[11].sourceNos).toEqual([12])
    expect(split.items[12].sourceNos).toEqual([])
    expect(split.preview.regenerate.join(' ')).toContain('相邻')

    const merged = mergePlan(split.items, 11)
    expect(merged.items).toHaveLength(24)
    expect(merged.items[11].title).toContain('（合并）')
    expect(merged.items[11].sourceNos).toEqual([12])
    expect(merged.items.at(-1)?.no).toBe(24)
  })

  it('调整顺序后集号连续，相关正文来源保持不变', () => {
    const plan = basePlan(5)
    const moved = reorderPlan(plan, 4, 1)
    expect(moved.map((row) => row.no)).toEqual([1, 2, 3, 4, 5])
    expect(moved[1].sourceNos).toEqual([5])
    expect(moved.at(-1)?.sourceNos).toEqual([4])
  })

  it('提前依赖后续集时报告时间线冲突', () => {
    const plan = basePlan(6)
    plan[0] = { ...plan[0], events: '承接第 6 集的结果继续追查。' }
    expect(timelineConflicts(plan).join(' ')).toContain('第 1 集提前依赖第 6 集')
    plan[0] = { ...plan[0], events: '回扣第 1 集的旧信。' }
    expect(timelineConflicts(plan)).toEqual([])
  })

  it('字段缺失或存在时间线冲突时阻断确认', () => {
    const plan = basePlan(3)
    const missing = plan.map((row, index) => (index === 1 ? { ...row, hook: '' } : row))
    const blocked = checkEpisodePlanGate({ items: missing, targetCount: 3, storyMissing: [] })
    expect(blocked.ok).toBe(false)
    expect(blocked.blockers.join(' ')).toContain('单集字段完整')

    const ready = checkEpisodePlanGate({ items: basePlan(24), targetCount: 24, storyMissing: [] })
    expect(ready.ok).toBe(true)
  })

  it('故事方案缺项时一并阻断确认，并点名缺哪几项', () => {
    const blocked = checkEpisodePlanGate({
      items: basePlan(4),
      targetCount: 4,
      storyMissing: ['故事梗概', '核心矛盾'],
    })
    expect(blocked.ok).toBe(false)
    const story = blocked.checks.find((row) => row.key === 'story')
    expect(story?.ok).toBe(false)
    expect(story?.note).toContain('故事梗概、核心矛盾')
  })

  it('字段缺失时点名缺哪几项，而不是只说缺少必填项', () => {
    const plan = basePlan(3)
    const missing = plan.map((row, index) => (index === 1 ? { ...row, hook: '', result: '' } : row))
    const blocked = checkEpisodePlanGate({ items: missing, targetCount: 3, storyMissing: [] })
    expect(blocked.checks.find((row) => row.key === 'fields')?.note).toContain('第 2 集缺剧情推进结果、结尾悬念')
  })

  it('阶段名写进七段之外时确认门禁不放行，并点名到集', () => {
    const plan = basePlan(5)
    const off = plan.map((row, index) => (index === 2 ? { ...row, stage: '矛盾升级' } : row))
    const blocked = checkEpisodePlanGate({ items: off, targetCount: 5, storyMissing: [] })
    const structure = blocked.checks.find((row) => row.key === 'structure')
    expect(structure?.ok).toBe(false)
    expect(structure?.note).toContain('第 3 集阶段名不在七段内')
  })

  it('集纲进度区分已排初稿与八项齐备，并给出未排集次', () => {
    const plan = basePlan(6)
    const partial = plan.map((row, index) => (index === 5 ? { ...row, hook: '', result: '' } : row))
    const progress = episodePlanProgress(partial, 20)
    expect(progress.total).toBe(20)
    expect(progress.drafted).toBe(6)
    expect(progress.complete).toBe(5)
    expect(progress.missingNos).toEqual([7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20])
    expect(progress.gaps.map((row) => row.label)).toEqual(['剧情推进结果', '结尾悬念'])
  })

  it('本地规划优先读取已存条目，缺失时按项目剧集建立默认规划', () => {
    const stored = basePlan(2)
    const content = {
      'episode.board': { items: JSON.stringify(stored) },
      'episode.1': { goal: '本地目标' },
    }
    expect(readEpisodeBoard(content, [], 0)).toHaveLength(2)
    const fallback = readEpisodeBoard({ 'episode.1': { goal: '本地目标' } }, [{ no: 1, title: '第一集' }], 1)
    expect(fallback[0].title).toBe('第一集')
    expect(fallback[0].goal).toBe('本地目标')
  })
})
