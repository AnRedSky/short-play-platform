import { describe, expect, it } from 'vitest'
import { packageHintText, pilotLimitsText, pilotTone, toPilotView } from '../../src/composables/videoPilot'

describe('小样试跑展示口径', () => {
  it('没有任何试跑时给出去做的事，而不是空白', () => {
    const view = toPilotView(null)
    expect(view.verdict).toBe('empty')
    expect(view.tone).toBe('idle')
    expect(view.text).toContain('还没有跑过小样')
    expect(view.rows).toEqual([])
  })

  it('全部成功即可转正式，行内保留原始时长供对照', () => {
    const view = toPilotView({
      verdict: 'ready',
      text: '小样 2 镜全部成功，可转整集正式提交',
      totals: { shots: 2, succeeded: 2, failed: 0, inflight: 0, runs: 2 },
      items: [
        {
          shot_number: 1,
          status: 'succeeded',
          duration_seconds: 4,
          source_duration_seconds: 5,
          resolution: '540x960',
          error_message: '',
        },
      ],
    })
    expect(view.verdict).toBe('ready')
    expect(view.tone).toBe('ok')
    expect(view.rows[0].shot).toBe('第 1 镜')
    expect(view.rows[0].status).toBe('已出片')
    expect(view.rows[0].text).toContain('4 秒（原 5 秒）')
    expect(view.rows[0].text).toContain('540x960')
    expect(view.rows[0].text).not.toContain('undefined')
  })

  it('有失败时按失败口径展示，原因原样透出', () => {
    const view = toPilotView({
      verdict: 'blocked',
      text: '小样 2 镜，成功 1 镜、失败 1 镜，先修失败镜头再转正式',
      totals: { shots: 2, succeeded: 1, failed: 1, inflight: 0, runs: 2 },
      items: [
        {
          shot_number: 2,
          status: 'failed',
          duration_seconds: 4,
          source_duration_seconds: 5,
          error_code: 'PROVIDER_UNAVAILABLE',
          error_message: '供应商不可达',
        },
      ],
    })
    expect(view.tone).toBe('bad')
    expect(view.rows[0].tone).toBe('bad')
    expect(view.rows[0].text).toContain('供应商不可达')
    expect(view.totals).toContain('失败 1')
  })

  it('在跑与未知状态都不被当成成功', () => {
    expect(pilotTone('running')).toBe('warn')
    expect(pilotTone('queued')).toBe('warn')
    expect(pilotTone('unknown-status')).toBe('idle')
    const view = toPilotView({
      verdict: 'pending',
      text: '小样 3 镜，其中 2 镜还在跑',
      totals: { shots: 3, succeeded: 0, failed: 0, inflight: 2, runs: 4 },
    })
    expect(view.tone).toBe('warn')
    expect(view.totals).toContain('在跑 2')
    expect(view.totals).toContain('累计试跑 4 次')
  })

  it('试跑档位与导出口径都说清压了多少、包里有什么', () => {
    expect(
      pilotLimitsText({ pilot: { shot_limit: 3, duration_limit_seconds: 4, resolution_scale: 0.5 } }),
    ).toBe('最多 3 镜 · 时长封顶 4 秒 · 分辨率按 50% 降档')
    expect(pilotLimitsText(null)).toBe('')
    expect(
      packageHintText({
        totals: { shots: 12, with_task: 10, outputs: 9, pilot_rows: 3 },
        include_pilot: true,
      }),
    ).toBe('本包 12 镜 · 已提交 10 · 产物 9 件 · 含小样 3 镜')
    expect(packageHintText(null)).toBe('')
  })
})
