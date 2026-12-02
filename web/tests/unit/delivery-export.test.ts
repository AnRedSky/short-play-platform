import { describe, expect, it } from 'vitest'
import {
  episodeOutputs,
  failureLines,
  latestOutput,
  manualQcPassed,
  manualQcText,
  manualUploadText,
  outputDigest,
  outputSourceLabel,
  readBatchReport,
  renderSuccessText,
} from '../../src/views/workspace/create/domain/delivery-export'

const rows = [
  { id: 'EO-SP-1-E02', no: 2, duration: '12 秒', status: '已输出', timeline: 'TL-2', size_bytes: 2097152, at: '2026-12-02 10:00' },
  { id: 'EO-SP-1-E01', no: 1, duration: '10 秒', status: '已输出', timeline: 'TL-1b', size_bytes: 1048576, at: '2026-12-02 11:00' },
  { id: 'EO-SP-1-E01', no: 1, duration: '9 秒', status: '已输出', timeline: 'TL-1a', size_bytes: 0, at: '2026-12-01 09:00' },
]

describe('成片记录读取', () => {
  it('按集取记录时保留后端顺序，最新一条排在前面', () => {
    const list = episodeOutputs(rows, 1)
    expect(list).toHaveLength(2)
    expect(latestOutput(rows, 1)?.timeline).toBe('TL-1b')
    expect(latestOutput(rows, 3)).toBeUndefined()
  })

  it('回执字段缺失时留空，不编造默认值', () => {
    expect(outputDigest(undefined)).toBeNull()
    const digest = outputDigest(rows[0])
    expect(digest).toEqual({
      code: 'EO-SP-1-E02',
      duration: '12 秒',
      status: '已输出',
      timeline: 'TL-2',
      size: '2.0 兆',
      at: '2026-12-02 10:00',
    })
    const empty = outputDigest({ id: 'EO-X', no: 1 })
    expect(empty?.size).toBe('')
    expect(empty?.duration).toBe('')
  })

  it('单集成功提示带集号、时长与记录编号', () => {
    expect(renderSuccessText(rows[1], 1)).toBe('第 1 集成片已生成，时长 10 秒，记录 EO-SP-1-E01')
    expect(renderSuccessText(undefined, 4)).toBe('第 4 集成片已生成')
  })
})

describe('人工成片来源与独立质检', () => {
  const manualPending = { id: 'EO-SP-1-E01', no: 1, source: '人工上传', source_text: '人工上传', qc_result: '待检' }
  const manualPassed = { ...manualPending, qc_result: '通过' }
  const rendered = { id: 'EO-SP-1-E02', no: 2, source: '系统渲染', source_text: '系统渲染', qc_result: '待检' }

  it('来源按后端标记展示，缺失时说明未记录', () => {
    expect(outputSourceLabel(manualPending)).toBe('人工上传')
    expect(outputSourceLabel(rendered)).toBe('系统渲染')
    expect(outputSourceLabel({ id: 'EO-X', no: 3 })).toBe('未记录')
    expect(outputSourceLabel(undefined)).toBe('未记录')
  })

  it('人工成片未质检不放行，系统渲染不重复判定', () => {
    expect(manualQcPassed(manualPending)).toBe(false)
    expect(manualQcPassed(manualPassed)).toBe(true)
    expect(manualQcPassed(rendered)).toBe(true)
    expect(manualQcPassed(undefined)).toBe(false)
  })

  it('质检结论文案区分尚无成片、无需单检、待检与通过', () => {
    expect(manualQcText(undefined)).toBe('尚无成片')
    expect(manualQcText(rendered)).toBe('系统渲染无需单集质检')
    expect(manualQcText(manualPending)).toBe('待检')
    expect(manualQcText(manualPassed)).toBe('通过')
  })

  it('上传成功提示带来源与下一步质检要求', () => {
    expect(manualUploadText(manualPending, 1)).toBe(
      '第 1 集人工成片已登记（来源：人工上传），需单集独立质检通过后才可参与交付。',
    )
  })
})

describe('批量导出回执', () => {
  it('成功与失败分开计数，失败原因保留后端原文', () => {
    const report = {
      requested: 3,
      created: 1,
      failed_count: 2,
      failed: [
        { episode: 2, message: '该集还没有时间线，先冻结一版时间线再输出' },
        { episode: 3, message: '时间线必须冻结后才能渲染' },
      ],
    }
    const result = readBatchReport(report)
    expect(result.created).toBe(1)
    expect(result.failures).toEqual([
      { episode: 2, reason: '该集还没有时间线，先冻结一版时间线再输出' },
      { episode: 3, reason: '时间线必须冻结后才能渲染' },
    ])
    expect(result.summary).toBe('共提交 3 集，成功 1 集，失败 2 集')
    expect(failureLines(result.failures)).toEqual([
      '第 2 集：该集还没有时间线，先冻结一版时间线再输出',
      '第 3 集：时间线必须冻结后才能渲染',
    ])
  })

  it('全部成功时只报总数', () => {
    const result = readBatchReport({ requested: 2, created: 2, failed: [] })
    expect(result.failures).toEqual([])
    expect(result.summary).toBe('共提交 2 集，全部成功')
  })

  it('回执缺字段时按零条处理，并把缺失原因说清楚', () => {
    const result = readBatchReport({ failed: [{ episode: 5 }] })
    expect(result.requested).toBe(0)
    expect(result.failures[0]).toEqual({ episode: 5, reason: '后端未给出原因' })
    expect(readBatchReport(undefined).summary).toBe('共提交 0 集，全部成功')
  })
})
