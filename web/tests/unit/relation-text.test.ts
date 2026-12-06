import { describe, expect, it } from 'vitest'
import { parseRelationText, readStoryRelations } from '../../src/views/workspace/create/domain/contracts'

const previous = [
  { id: 'relation-1', from: '陈默', to: '陈立国', type: '父子', startEp: '3', change: '第 8 集反目' },
  { id: 'relation-2', from: '陈默', to: '林夏', type: '搭档', startEp: '5', change: '' },
]

describe('人物关系文本解析', () => {
  it('认箭头与破折号两种写法，带类型', () => {
    const rows = parseRelationText('陈默 → 陈立国：父子\n陈默 — 林夏：搭档')
    expect(rows.map((row) => `${row.from}|${row.to}|${row.type}`)).toEqual([
      '陈默|陈立国|父子',
      '陈默|林夏|搭档',
    ])
  })

  it('只改类型时保留原来的起步集与变化说明', () => {
    const rows = parseRelationText('陈默 → 陈立国：养父子', previous)
    expect(rows[0].id).toBe('relation-1')
    expect(rows[0].type).toBe('养父子')
    expect(rows[0].startEp).toBe('3')
    expect(rows[0].change).toBe('第 8 集反目')
  })

  it('新增一行也能建出结构化条目', () => {
    const rows = parseRelationText('陈默 → 陈立国：父子\n林夏 → 老周：上下级', previous)
    expect(rows).toHaveLength(2)
    expect(rows[1].from).toBe('林夏')
    expect(rows[1].id).toBe('relation-2')
  })

  it('空文本解析为空，不会凭空造出关系', () => {
    expect(parseRelationText('')).toEqual([])
    expect(parseRelationText('   \n  ')).toEqual([])
  })

  it('没有结构化副本时，读取回落到纯文本解析', () => {
    const content = { story: { relations: '陈默 → 陈立国：父子' } }
    const rows = readStoryRelations(content)
    expect(rows).toHaveLength(1)
    expect(rows[0].to).toBe('陈立国')
  })

  it('没写成「甲 → 乙」的行只留下人物名，交给页面决定是否覆盖关系图', () => {
    const rows = parseRelationText('陈默和林夏是搭档')
    expect(rows[0].from).toBe('陈默和林夏是搭档')
    expect(rows[0].to).toBe('')
  })

  it('结构化关系默认只返回双方都写了的；关系编辑器可要求带上空行', () => {
    const content = {
      'story.relationships': {
        items: JSON.stringify([
          { id: 'relation-1', from: '陈默', to: '陈立国', type: '父子' },
          { id: 'relation-2', from: '', to: '', type: '', startEp: '1', change: '' },
        ]),
      },
    }
    expect(readStoryRelations(content)).toHaveLength(1)
    const rows = readStoryRelations(content, { includeBlank: true })
    expect(rows).toHaveLength(2)
    expect(rows[1].id).toBe('relation-2')
  })
})
