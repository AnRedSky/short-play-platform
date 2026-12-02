import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../src/services/projects', () => ({ projectApi: { summary: vi.fn() } }))
vi.mock('../../src/services/post', () => ({
  postApi: { outputs: vi.fn(), renderEpisode: vi.fn(), outputEpisodes: vi.fn() },
}))
vi.mock('../../src/services/video', () => ({
  videoApi: {
    stage: vi.fn(),
    submitForShot: vi.fn(),
    pause: vi.fn(),
    retry: vi.fn(),
    selectCandidate: vi.fn(),
  },
}))
vi.mock('../../src/services/creation', () => ({
  creationApi: {
    readEpisodeScript: vi.fn(),
    saveEpisodeScript: vi.fn(),
    createBrief: vi.fn(),
    generateCreativePlans: vi.fn(),
    selectCreativePlan: vi.fn(),
    createBlankScript: vi.fn(),
    reviewScript: vi.fn(),
    createCharacter: vi.fn(),
    deleteCharacter: vi.fn(),
  },
}))

import { ApiError } from '../../src/api'
import { projectApi } from '../../src/services/projects'
import { postApi } from '../../src/services/post'
import { videoApi } from '../../src/services/video'
import { describeWorkbenchError, runWithRetry, workbenchApi } from '../../src/services/workbench'

function apiError(status: number, code: string, message: string) {
  return new ApiError(status, { error: { code, message } } as never)
}

describe('工作台失败提示', () => {
  it('已知失败码补上「下一步」，原文与提示都保留', () => {
    const hint = describeWorkbenchError(
      apiError(409, 'TIMELINE_NOT_FROZEN', '时间线必须先冻结才能渲染成片'),
    )
    expect(hint.code).toBe('TIMELINE_NOT_FROZEN')
    expect(hint.message).toContain('时间线必须先冻结才能渲染成片')
    expect(hint.message).toContain('下一步：剪辑与合成：先冻结这一集的时间线，再回来导出')
    expect(hint.raw).toBe('时间线必须先冻结才能渲染成片')
    expect(hint.retryable).toBe(false)
  })

  it('未知失败码保留后端原文，不套用别人的下一步', () => {
    const hint = describeWorkbenchError(apiError(400, 'VALIDATION_ERROR', '标题不能为空'))
    expect(hint.message).toBe('标题不能为空')
    expect(hint.raw).toBe('')
    expect(hint.retryable).toBe(false)
  })

  it('服务端瞬时故障标记为可重试，网络异常也按临时故障处理', () => {
    expect(describeWorkbenchError(apiError(503, 'MEDIA_RENDER_FAILED', '渲染服务暂不可用')).retryable).toBe(true)
    expect(describeWorkbenchError(new TypeError('Failed to fetch')).retryable).toBe(true)
    expect(describeWorkbenchError(new TypeError('Failed to fetch')).message).toBe('Failed to fetch')
  })
})

describe('工作台重试', () => {
  it('临时故障重发一次即成功时不再抛错', async () => {
    const run = vi
      .fn()
      .mockRejectedValueOnce(apiError(503, 'STATE_CONFLICT', '服务繁忙'))
      .mockResolvedValueOnce({ ok: true })
    await expect(runWithRetry(run, { delayMs: 0 })).resolves.toEqual({ ok: true })
    expect(run).toHaveBeenCalledTimes(2)
  })

  it('校验类失败不重发，一次就交回页面', async () => {
    const run = vi.fn().mockRejectedValue(apiError(422, 'VALIDATION_ERROR', '参数不合法'))
    await expect(runWithRetry(run, { delayMs: 0 })).rejects.toThrow('参数不合法')
    expect(run).toHaveBeenCalledTimes(1)
  })

  it('重试次数用尽后仍抛出最后一次失败', async () => {
    const run = vi.fn().mockRejectedValue(apiError(500, 'STATE_CONFLICT', 'still down'))
    // 英文原因不再原样透到界面：统一换成中文兜底，重试与否不影响这条口径。
    await expect(runWithRetry(run, { retries: 2, delayMs: 0 })).rejects.toThrow('服务暂时不可用（状态码 500）')
    expect(run).toHaveBeenCalledTimes(3)
  })
})

describe('工作台聚合读取', () => {
  beforeEach(() => {
    vi.mocked(projectApi.summary).mockReset()
    vi.mocked(postApi.outputs).mockReset()
  })

  it('一次取回项目汇总与成片台账', async () => {
    vi.mocked(projectApi.summary).mockResolvedValue({
      project: { id: 'P1', code: 'SP-1' },
    } as never)
    vi.mocked(postApi.outputs).mockResolvedValue({ rows: [{ id: 'EO-1', no: 1 }] } as never)

    const snapshot = await workbenchApi.load('P1')
    expect(snapshot.project.code).toBe('SP-1')
    expect(snapshot.outputs).toHaveLength(1)
    expect(snapshot.outputsError).toBe('')
  })

  it('成片台账失败不阻断页面，改为空清单并给出说明', async () => {
    vi.mocked(projectApi.summary).mockResolvedValue({ project: { id: 'P1' } } as never)
    vi.mocked(postApi.outputs).mockRejectedValue(apiError(503, 'STATE_CONFLICT', '台账暂不可用'))

    const snapshot = await workbenchApi.load('P1')
    expect(snapshot.outputs).toEqual([])
    expect(snapshot.outputsError).toContain('台账暂不可用')
  })
})

describe('视频阶段动作经适配层落到服务', () => {
  it('提交、暂停、重试、选中与聚合读取都只走一条入口', async () => {
    vi.mocked(videoApi.stage).mockResolvedValue({ shots: [] } as never)
    vi.mocked(videoApi.submitForShot).mockResolvedValue({ id: 'T-1' } as never)
    vi.mocked(videoApi.pause).mockResolvedValue(undefined as never)
    vi.mocked(videoApi.retry).mockResolvedValue(undefined as never)
    vi.mocked(videoApi.selectCandidate).mockResolvedValue({} as never)

    await workbenchApi.videoStage('P1', 2)
    await workbenchApi.submitShotVideo('P1', { shotId: 'S1', prompt: '雨夜推镜', episode: 2 })
    await workbenchApi.pauseTask('T-1')
    await workbenchApi.retryTask('T-1')
    await workbenchApi.selectCandidate('S1', 'T-1')

    expect(videoApi.stage).toHaveBeenCalledWith('P1', 2)
    expect(videoApi.submitForShot).toHaveBeenCalledWith('P1', {
      shotId: 'S1',
      prompt: '雨夜推镜',
      episode: 2,
    })
    expect(videoApi.pause).toHaveBeenCalledWith('T-1')
    expect(videoApi.retry).toHaveBeenCalledWith('T-1')
    expect(videoApi.selectCandidate).toHaveBeenCalledWith('S1', 'T-1')
  })
})
