import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  characterLine,
  consistencyLine,
  episodeLine,
  missingEpisodesText,
  ruleLine,
  seriesActionHint,
  seriesCoverageText,
  seriesResultLabel,
  seriesResultTone,
  topRules,
} from '../../src/composables/seriesQuality'

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function report(overrides: Record<string, any> = {}) {
  return {
    result: 'REVIEW_REQUIRED',
    totals: {
      episodes: 3,
      covered: 2,
      pass: 1,
      review: 0,
      fail: 1,
      missing: 1,
      consistencyBlocking: 0,
      characters: 0,
    },
    missingEpisodes: [3],
    rules: [
      { rule: 'Q-A02', dimension: '人物一致性', items: 3, blocking: 1, episodesText: '第 1 集、第 2 集' },
      { rule: 'Q-E01', dimension: '剧情连续性', items: 1, blocking: 1, episodesText: '第 2 集' },
    ],
    characters: [],
    consistency: [],
    hints: [],
    ...overrides,
  }
}

describe('整剧质检口径', () => {
  it('结论与色调一一对应', () => {
    expect(seriesResultLabel('PASS')).toBe('通过')
    expect(seriesResultLabel('REVIEW_REQUIRED')).toBe('待复核')
    expect(seriesResultLabel('FAIL')).toBe('未通过')
    expect(seriesResultLabel(undefined)).toBe('待复核')
    expect(seriesResultTone('PASS')).toBe('ok')
    expect(seriesResultTone('FAIL')).toBe('bad')
    expect(seriesResultTone('REVIEW_REQUIRED')).toBe('warn')
  })

  it('覆盖口径按集数与各档结论拼成一句', () => {
    expect(seriesCoverageText(report())).toBe(
      '3 集计划 · 2 集已出结论 · 通过 1 · 待复核 0 · 未通过 1 · 未质检 1',
    )
    expect(seriesCoverageText(null)).toBe('尚未生成整剧报告')
    expect(missingEpisodesText(report())).toBe('待质检：第 3 集')
    expect(missingEpisodesText(report({ missingEpisodes: [] }))).toBe('全部集已出结论')
  })

  it('规则只展示靠前几条并按命中位置说明影响范围', () => {
    expect(topRules(report(), 1)).toHaveLength(1)
    expect(topRules(report(), 1)[0].rule).toBe('Q-A02')
    expect(topRules(null)).toEqual([])
    expect(ruleLine(report().rules[0])).toBe('第 1 集、第 2 集 · 命中 3 处 · 阻断 1 处')
  })

  it('角色与单集文案不丢集号', () => {
    expect(
      characterLine({
        episodesText: '第 1 集、第 2 集',
        baselineVersion: 2,
        text: '视觉基线偏离第 2 集',
      }),
    ).toBe('第 1 集、第 2 集 · 基线第 2 版 · 视觉基线偏离第 2 集')
    expect(characterLine({ episodesText: '第 1 集', text: '仅记录待核集' })).toContain('未定基线')
    expect(episodeLine({ resultLabel: '未通过', issues: 2 })).toBe('未通过 · 问题 2 项')
    expect(episodeLine({ resultLabel: '未质检', issues: 0 })).toBe('未质检')
    expect(consistencyLine({ episode: 2, level: '阻断', text: '成片文件已不在存储里' })).toBe(
      '第 2 集 · 阻断 · 成片文件已不在存储里',
    )
    expect(consistencyLine({ episode: null, level: '告警', text: '终审过期' })).toBe('整剧 · 告警 · 终审过期')
  })

  it('下一步动作按缺口优先级给出，只有一种主因', () => {
    expect(seriesActionHint(null)).toBe('')
    expect(seriesActionHint(report())).toBe('还有集没跑质检，补齐后整剧结论才成立')
    expect(
      seriesActionHint(
        report({
          missingEpisodes: [],
          totals: { episodes: 2, covered: 2, pass: 1, review: 0, fail: 1, missing: 0, consistencyBlocking: 0, characters: 0 },
        }),
      ),
    ).toBe('存在未通过集，返工后需重新质检才能闭环')
    expect(
      seriesActionHint(
        report({
          missingEpisodes: [],
          totals: { episodes: 2, covered: 2, pass: 2, review: 0, fail: 0, missing: 0, consistencyBlocking: 1, characters: 0 },
        }),
      ),
    ).toBe('交付一致性有阻断差异，先处理再出包')
    expect(
      seriesActionHint(
        report({
          missingEpisodes: [],
          totals: { episodes: 2, covered: 2, pass: 2, review: 0, fail: 0, missing: 0, consistencyBlocking: 0, characters: 2 },
        }),
      ),
    ).toBe('角色跨集问题需人工复核，确认是否统一返工')
    expect(
      seriesActionHint(
        report({
          missingEpisodes: [],
          totals: { episodes: 2, covered: 2, pass: 2, review: 0, fail: 0, missing: 0, consistencyBlocking: 0, characters: 0 },
        }),
      ),
    ).toBe('')
  })
})

describe('整剧结论里的待终审口径', () => {
  it('尚未通过终审的集按待复核给提示，而不是混进未通过', () => {
    expect(
      seriesActionHint(
        report({
          missingEpisodes: [],
          totals: {
            episodes: 1,
            covered: 0,
            pass: 0,
            review: 0,
            fail: 0,
            missing: 0,
            consistencyBlocking: 0,
            consistencyPending: 1,
            characters: 0,
          },
        }),
      ),
    ).toBe('有集尚未通过终审，终审通过后整剧结论才成立')
  })

  it('缺集优先提示补质检，真阻断优先提示处理交付包', () => {
    const base = { episodes: 2, covered: 1, pass: 1, review: 0, fail: 0, characters: 0 }
    expect(
      seriesActionHint(
        report({ missingEpisodes: [2], totals: { ...base, missing: 1, consistencyBlocking: 0, consistencyPending: 1 } }),
      ),
    ).toBe('还有集没跑质检，补齐后整剧结论才成立')
    expect(
      seriesActionHint(
        report({ missingEpisodes: [], totals: { ...base, covered: 2, pass: 2, missing: 0, consistencyBlocking: 1, consistencyPending: 1 } }),
      ),
    ).toBe('交付一致性有阻断差异，先处理再出包')
  })
})

describe('质量报告页的待终审去处', () => {
  it('待终审时给出能真的走到的入口，并按终审权限置灰', () => {
    const page = readFileSync(resolve(__dirname, '../../src/views/quality/index.vue'), 'utf8')
    expect(page).toContain('consistencyPending')
    expect(page).toContain("$router.push('/post/review')")
    expect(page).toContain("permissionHint('final.review')")
    expect(page).toContain(':disabled="!canReview"')
    expect(page).toContain('打开最终成片审核')
  })
})
