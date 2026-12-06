import { describe, expect, it } from 'vitest'
import { buildStoryFieldViews } from '../../src/views/workspace/create/domain/story-fields'

describe('buildStoryFieldViews', () => {
  it('正式字段有值时只用正式值，不带素材来源', () => {
    const rows = buildStoryFieldViews({ synopsis: '主角在雨夜找回被烧掉的信。' }, {
      synopsis: { value: '创作简报里的旧稿', source: '创作简报' },
    })
    const synopsis = rows.find((row) => row.key === 'synopsis')
    expect(synopsis).toMatchObject({ value: '主角在雨夜找回被烧掉的信。', source: '', missing: false })
  })

  it('正式字段为空时列出素材与来源，并标为待补', () => {
    const rows = buildStoryFieldViews({}, {
      oneLine: { value: '第四封信到了', source: '创意方向的卖点' },
    })
    const oneLine = rows.find((row) => row.key === 'oneLine')
    expect(oneLine).toMatchObject({ value: '第四封信到了', source: '创意方向的卖点', missing: true })
  })

  it('没有素材时只显示待补，不编造内容', () => {
    const rows = buildStoryFieldViews({ conflict: '   ' })
    const conflict = rows.find((row) => row.key === 'conflict')
    expect(conflict).toMatchObject({ value: '', source: '', missing: true })
  })

  it('七项固定顺序，不因入参顺序变化', () => {
    const rows = buildStoryFieldViews({})
    expect(rows.map((row) => row.key)).toEqual([
      'oneLine',
      'synopsis',
      'theme',
      'background',
      'mainline',
      'conflict',
      'ending',
    ])
  })
})
