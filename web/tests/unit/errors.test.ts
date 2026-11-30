import { describe, expect, it } from 'vitest'
import { ApiError } from '../../src/api'
import { describeError, errorCode } from '../../src/api/errors'

describe('失败回执的下一步提示', () => {
  it('供应商未配置：保留后端原话并补上要去的页面', () => {
    const error = new ApiError(409, {
      error: {
        code: 'PROVIDER_NOT_CONFIGURED',
        message: '「视频生成」还没有可用的模型供应商：请先登记供应商并完成连通性验证',
      },
    })
    const text = describeError(error)
    expect(text).toContain('还没有可用的模型供应商')
    expect(text).toContain('下一步：模型资源 · 供应商与模型')
  })

  it('细分失败码落在 details 上时同样识别', () => {
    const error = new ApiError(409, {
      error: {
        code: 'CONFLICT',
        message: 'Plan version must be frozen before dispatching shots',
        details: { code: 'plan_not_frozen' },
      },
    })
    expect(errorCode(error)).toBe('plan_not_frozen')
    expect(describeError(error)).toContain('下一步：分镜设计：先固化计划版本')
  })

  it('未知失败码只回原话，不硬凑动作', () => {
    class Boom extends Error {}
    expect(describeError(new Boom('网络中断'))).toBe('网络中断')
    expect(describeError(new Error(''))).toBe('操作失败，请稍后重试')
  })

  it('已有下一步说明时不重复追加', () => {
    const message = '未配置。下一步：模型资源 · 供应商与模型：登记供应商并完成连通性验证，再把它配成该能力的主模型'
    const error = new ApiError(409, { error: { code: 'PROVIDER_NOT_CONFIGURED', message } })
    expect(describeError(error)).toBe(message)
  })
})
