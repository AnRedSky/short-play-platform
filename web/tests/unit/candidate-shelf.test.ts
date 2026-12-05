import { describe, expect, it } from 'vitest'
import {
  CANDIDATE_LIMIT,
  appendCandidate,
  candidateShelfNote,
  candidatesFileName,
  candidatesToJson,
  exportStamp,
  type AssistCandidate,
} from '../../src/views/workspace/create/domain/candidate-shelf'

function row(index: number): AssistCandidate {
  return { title: `第 ${index} 次生成`, model: '本机主模型', text: `正文 ${index}`, at: `2026-12-05 10:${String(index).padStart(2, '0')}` }
}

describe('候选结果库', () => {
  it('没满时直接追加，不丢东西', () => {
    const result = appendCandidate([row(1), row(2)], row(3), 5)
    expect(result.rows.map((item) => item.title)).toEqual(['第 1 次生成', '第 2 次生成', '第 3 次生成'])
    expect(result.dropped).toEqual([])
  })

  it('满了挤掉最早的一条，并回报被挤掉的是哪条', () => {
    const result = appendCandidate([row(1), row(2), row(3)], row(4), 3)
    expect(result.rows.map((item) => item.title)).toEqual(['第 2 次生成', '第 3 次生成', '第 4 次生成'])
    expect(result.dropped.map((item) => item.title)).toEqual(['第 1 次生成'])
  })

  it('同一标题同一时间不重复入库', () => {
    const result = appendCandidate([row(1)], row(1), 3)
    expect(result.rows).toHaveLength(1)
  })

  it('默认上限是四十条，标题文案随余量变化', () => {
    expect(CANDIDATE_LIMIT).toBe(40)
    expect(candidateShelfNote(0)).toBe('还没有保留任何候选')
    expect(candidateShelfNote(3)).toContain('3/40')
    expect(candidateShelfNote(40)).toContain('先导出')
  })

  it('导出文本带项目号、导出时间与条数，可回读', () => {
    const text = candidatesToJson([row(1), row(2)], { projectId: 'p-1', projectName: '验收项目', exportedAt: '2026-12-05 23:30' })
    const parsed = JSON.parse(text)
    expect(parsed.count).toBe(2)
    expect(parsed.projectId).toBe('p-1')
    expect(parsed.candidates[1].text).toBe('正文 2')
  })

  it('导出文件名带项目短码与到分钟的时间，缺省时也不为空', () => {
    const stamp = exportStamp(new Date(2026, 11, 5, 23, 7))
    expect(stamp).toBe('202612052307')
    expect(candidatesFileName('WSP03CHECK', stamp)).toBe('候选结果-WSP03CHECK-202612052307.json')
    expect(candidatesFileName('', '')).toContain('workspace')
  })
})
