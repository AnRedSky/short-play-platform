import { describe, expect, it } from 'vitest'

import { batchFailureHint, toBatchView } from '../../src/composables/videoBatch'
import type { Row } from '../../src/services/types.ts'

const result: Row = {
  summary: '本集 3 镜，新提交 2，未通过 1',
  concurrency: { limit: 4, inflight: 1, used: 2 },
  items: [
    { shot_id: 's1', shot_number: 1, status: 'created' },
    { shot_id: 's2', shot_number: 2, status: 'created' },
    {
      shot_id: 's3',
      shot_number: 3,
      status: 'failed',
      code: 'PLAN_NOT_FROZEN',
      message: '分镜计划未固化，不能提交生成',
    },
  ],
}

describe('按集批量提交口径', () => {
  it('汇总取后端原话，失败项逐镜摊开并保留业务码', () => {
    const view = toBatchView(result)
    expect(view).not.toBeNull()
    expect(view?.summary).toBe('本集 3 镜，新提交 2，未通过 1')
    expect(view?.limit).toBe(4)
    expect(view?.inflight).toBe(1)
    expect(view?.failures).toEqual([
      {
        shotId: 's3',
        shotNumber: 3,
        message: '分镜计划未固化，不能提交生成',
        code: 'PLAN_NOT_FROZEN',
      },
    ])
    expect(batchFailureHint(view)).toContain('可逐镜重提')
  })

  it('没有批量结果或没有失败项时给出可继续操作的话', () => {
    expect(toBatchView(undefined)).toBeNull()
    expect(batchFailureHint(null)).toBe('')
    const clean = toBatchView({
      summary: '本集 2 镜，新提交 2',
      concurrency: { limit: 4, inflight: 0, used: 2 },
      items: [
        { shot_id: 's1', shot_number: 1, status: 'created' },
        { shot_id: 's2', shot_number: 2, status: 'created' },
      ],
    })
    expect(clean?.failures).toEqual([])
    expect(batchFailureHint(clean)).toContain('没有未通过的镜头')
    // 缺字段时不抛错，按默认值兜底。
    expect(toBatchView({ items: [{ shot_id: 's1', status: 'failed' }] })).toMatchObject({
      summary: '未收到逐镜结论',
      failures: [{ message: '后端未给出失败原因' }],
    })
  })
})
