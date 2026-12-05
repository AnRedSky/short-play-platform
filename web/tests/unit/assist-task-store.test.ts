import { beforeEach, describe, expect, it, vi } from 'vitest'
import { clearPending, elapsedSince, readPending, savePending } from '../../src/views/workspace/create/domain/assist-task-store'

const memory = new Map<string, string>()

beforeEach(() => {
  memory.clear()
  vi.stubGlobal('window', {
    sessionStorage: {
      getItem: (key: string) => memory.get(key) ?? null,
      setItem: (key: string, value: string) => void memory.set(key, value),
      removeItem: (key: string) => void memory.delete(key),
    },
  })
})

const pending = {
  projectId: 'P-1',
  taskId: 'task-abc',
  task: 'episode_plans',
  taskLabel: '生成分集大纲',
  stageKey: 'script',
  ep: 1,
  planStart: 7,
  sceneId: '',
  submittedAt: '2026-12-05T22:40:00.000Z',
  modelLabel: '主模型',
}

describe('进行中任务跨页面保留', () => {
  it('存下后能按项目读回，足够还原界面', () => {
    savePending(pending)
    const row = readPending('P-1')
    expect(row?.taskId).toBe('task-abc')
    expect(row?.planStart).toBe(7)
    expect(row?.taskLabel).toBe('生成分集大纲')
  })

  it('换了项目不接别人的任务', () => {
    savePending(pending)
    expect(readPending('P-2')).toBeNull()
  })

  it('任务结束或取消后记录被清掉', () => {
    savePending(pending)
    clearPending()
    expect(readPending('P-1')).toBeNull()
  })

  it('恢复时把已过去的秒数接上，不从零重数', () => {
    expect(elapsedSince(pending.submittedAt, Date.parse('2026-12-05T22:41:12.000Z'))).toBe(72)
    expect(elapsedSince('', Date.now())).toBe(0)
  })
})
