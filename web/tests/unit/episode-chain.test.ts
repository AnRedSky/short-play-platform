import { describe, expect, it } from 'vitest'
import {
  chainBlockers,
  chainEstimated,
  chainPercent,
  chainSteps,
  chainSummary,
  episodeChain,
  episodeOverview,
} from '../../src/views/workspace/create/domain/episode-chain'

const steps = [
  { key: 'script', name: '剧本', done: true, index: 0 },
  { key: 'storyboard', name: '分镜', done: true, index: 1 },
  { key: 'asset', name: '素材', done: false, index: 2 },
  { key: 'cut', name: '剪辑', done: false, index: 3 },
  { key: 'voice', name: '声音', done: false, index: 4 },
  { key: 'qc', name: '质检', done: false, index: 5 },
  { key: 'output', name: '出片', done: false, index: 6 },
]

describe('单集执行链', () => {
  it('七步顺序由后端步骤表决定，当前步是第一个未完成步', () => {
    const chain = chainSteps({ no: 1, steps })
    expect(chain.map((step) => step.key)).toEqual([
      'script',
      'storyboard',
      'asset',
      'cut',
      'voice',
      'qc',
      'output',
    ])
    expect(chain.filter((step) => step.current).map((step) => step.key)).toEqual(['asset'])
    expect(chain[0].done).toBe(true)
  })

  it('没有步骤表时按集状态估算并标记，不冒充后端派生', () => {
    expect(chainEstimated({ no: 1 })).toBe(true)
    expect(chainEstimated({ no: 1, steps })).toBe(false)
    const estimated = episodeChain({ no: 1, status: '待成片' })
    expect(estimated.estimated).toBe(true)
    expect(estimated.steps.filter((step) => step.done)).toHaveLength(4)
    expect(estimated.steps[4].current).toBe(true)
  })

  it('一句话说明完成几步与当前步骤，已完成不再指向下一步', () => {
    const row = { no: 2, doneSteps: 2, totalSteps: 7, step: 'asset', stepName: '素材', status: '进行中' }
    expect(chainSummary(row)).toBe('已完成 2 / 7 步，当前在「素材」· 进行中')
    expect(chainSummary({ no: 3, doneSteps: 7, totalSteps: 7, status: '已完成' })).toContain(
      '成片已登记',
    )
    expect(chainSummary(undefined)).toBe('暂无集状态')
  })

  it('阻断原因以后端为准，标了阻塞却没原因时如实说明', () => {
    expect(chainBlockers({ status: '已阻塞', blocks: ['项目当前为已暂停'] })).toEqual([
      '项目当前为已暂停',
    ])
    expect(chainBlockers({ status: '已阻塞', blocks: [] })).toEqual([
      '集状态为已阻塞，但后端没有给出原因',
    ])
    expect(chainBlockers({ status: '进行中', blocks: [] })).toEqual([])
  })

  it('进度只用于展示，全剧概览保留五档零值', () => {
    expect(chainPercent({ doneSteps: 2, totalSteps: 7 })).toBe(29)
    expect(chainPercent({})).toBe(0)
    expect(chainPercent({ doneSteps: 9, totalSteps: 7 })).toBe(100)
    expect(episodeOverview([{ status: '已完成' }, { status: '进行中' }, {}])).toEqual([
      { status: '未开始', count: 1 },
      { status: '进行中', count: 1 },
      { status: '待成片', count: 0 },
      { status: '已完成', count: 1 },
      { status: '已阻塞', count: 0 },
    ])
  })
})
