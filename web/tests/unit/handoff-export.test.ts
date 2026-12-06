import { describe, expect, it } from 'vitest'
import { buildHandoffPackage, handoffFileName } from '../../src/views/workspace/create/domain/handoff-export'
import type { NeedGroup } from '../../src/views/workspace/create/domain/final-cut'

const GROUPS: NeedGroup[] = [
  {
    key: '人物',
    note: '按出场人物整理',
    pending: 2,
    items: [
      {
        id: 'cast-su',
        name: '苏晴',
        subtitle: '第 1 集 第 01 场',
        desc: '',
        note: '全剧主角',
        fields: [
          { key: 'age', label: '年龄', value: '二十九岁' },
          { key: 'look', label: '外形', value: '' },
        ],
      },
    ],
  },
  { key: '场景', note: '', items: [] },
]

describe('生产交接清单', () => {
  it('按六类分组输出条目、字段缺口与待补说明', () => {
    const text = buildHandoffPackage({
      projectName: '账页',
      version: 'v4',
      handoffAt: '2026/12/6 17:04:52',
      exportedAt: '2026/12/6 18:00:00',
      groups: GROUPS,
    })
    expect(text).toContain('# 《账页》生产交接清单')
    expect(text).toContain('- 剧本版本：第 4 版')
    expect(text).toContain('## 人物（1 项）')
    expect(text).toContain('### 1. 苏晴')
    expect(text).toContain('- 年龄：二十九岁')
    expect(text).toContain('- 外形：（待补）')
    expect(text).toContain('补充说明：全剧主角')
    expect(text).toContain('待补：另有 2 处正文信息未写全')
    expect(text).toContain('## 场景（0 项）')
    expect(text).toContain('本类暂无需求。')
  })

  it('文件名带项目与版本，并清掉路径不允许的字符', () => {
    expect(handoffFileName({ projectName: '账页/第一季', version: 'v4', groups: [] })).toBe(
      '《账页-第一季》生产交接清单-第4版.md',
    )
  })
})
