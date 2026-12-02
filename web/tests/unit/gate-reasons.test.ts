import { describe, expect, it } from 'vitest'
import { gateFailureReasons } from '../../src/services/workbench'
import { ApiError } from '../../src/api'

function gateError(details: unknown): ApiError {
  return new ApiError(409, {
    error: {
      code: 'GENERATION_GATE_FAILED',
      message: '提交前校验未通过',
      details,
      request_id: 'r-1',
    },
  } as never)
}

describe('提交前门禁的逐条原因', () => {
  it('只取失败项的原话，按后端给的顺序排列', () => {
    const reasons = gateFailureReasons(
      gateError({
        checks: [
          { code: 'CONTRACT_FROZEN', ok: false, message: '分镜计划尚未固化：先冻结计划' },
          { code: 'ASSET_READY', ok: true, message: '' },
          { code: 'BUDGET_AVAILABLE', ok: false, message: '项目预算已用尽，新生成任务已被阻断' },
        ],
      }),
    )
    expect(reasons).toEqual([
      '分镜计划尚未固化：先冻结计划',
      '项目预算已用尽，新生成任务已被阻断',
    ])
  })

  it('不是门禁失败时不给原因，交给通用失败描述', () => {
    expect(gateFailureReasons(new Error('断网'))).toEqual([])
    expect(gateFailureReasons(gateError({}))).toEqual([])
    expect(gateFailureReasons(gateError({ checks: 'not-an-array' }))).toEqual([])
  })
})
