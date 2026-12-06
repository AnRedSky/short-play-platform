import { describe, expect, it } from 'vitest'
import { propArchiveGaps, sceneArchiveGaps } from '../../src/views/workspace/create/domain/asset-fields'

describe('场景与道具档案缺口', () => {
  it('场景四项齐全时不再报缺', () => {
    const row = { layout: '卸货平台', light: '钠灯', color: '冷蓝', props: '木箱' }
    expect(sceneArchiveGaps(row)).toEqual([])
  })

  it('场景缺光线与陈设时按固定顺序报出', () => {
    const row = { layout: '卸货平台', light: '  ', color: '冷蓝', props: '' }
    expect(sceneArchiveGaps(row)).toEqual(['光线', '陈设'])
  })

  it('道具缺说明与归属时报出两项', () => {
    const row = { look: '玉镯', description: '', owner: '' }
    expect(propArchiveGaps(row)).toEqual(['说明', '归属'])
  })
})
