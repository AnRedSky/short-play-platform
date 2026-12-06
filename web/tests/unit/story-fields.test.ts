import { describe, expect, it } from 'vitest'
import {
  buildStoryFieldViews,
  moveRow,
  readStoryEventLines,
  readStoryEvents,
  storyEventsForEpisode,
  writeStoryEventLines,
} from '../../src/views/workspace/create/domain/story-fields'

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

describe('关键事件读写', () => {
  it('三种分隔都能拆开，空白行不算事件，没标集号的按全剧处理', () => {
    const rows = readStoryEventLines('第一件\n\n第2集｜第二件；第 3 集：第三件; 第四件 ')
    expect(rows).toEqual([
      { episode: null, text: '第一件' },
      { episode: 2, text: '第二件' },
      { episode: 3, text: '第三件' },
      { episode: null, text: '第四件' },
    ])
    expect(readStoryEventLines(undefined)).toEqual([])
  })

  it('写回一行一件：有集号带前缀，空行与首尾空格丢掉', () => {
    expect(
      writeStoryEventLines([
        { episode: 1, text: ' 第一件 ' },
        { episode: null, text: '' },
        { episode: null, text: '第二件' },
      ]),
    ).toBe('第1集｜第一件\n第二件')
    expect(writeStoryEventLines([{ episode: 2, text: '  ' }])).toBe('')
  })

  it('取事件文字时不把集号混进正文，按集筛选只认标了该集的那件', () => {
    const text = '第1集｜甲；乙；第2集｜丙'
    expect(readStoryEvents(text)).toEqual(['甲', '乙', '丙'])
    expect(storyEventsForEpisode(text, 1)).toEqual(['甲'])
    expect(storyEventsForEpisode(text, 2)).toEqual(['丙'])
    expect(storyEventsForEpisode(text, 3)).toEqual([])
  })

  it('上移下移换位置，越界与原地不动不改数据', () => {
    const rows = ['甲', '乙', '丙']
    expect(moveRow(rows, 2, 0)).toEqual(['丙', '甲', '乙'])
    expect(moveRow(rows, 0, 1)).toEqual(['乙', '甲', '丙'])
    expect(moveRow(rows, 1, 1)).toBe(rows)
    expect(moveRow(rows, -1, 0)).toBe(rows)
    expect(moveRow(rows, 0, 3)).toBe(rows)
    expect(moveRow([{ text: '甲' }, { text: '乙' }], 1, 0)).toEqual([{ text: '乙' }, { text: '甲' }])
  })
})
