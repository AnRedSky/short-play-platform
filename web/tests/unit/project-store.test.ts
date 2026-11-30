import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useProjectStore } from '../../src/stores/project'

const list = vi.fn(async () => ({
  rows: [
    { id: 'SP-10001', name: '甲项目', status: '制作中' },
    { id: 'SP-10002', name: '乙项目', status: '筹备中' },
  ],
  total: 2,
}))

vi.mock('../../src/services/projects', () => ({ projectApi: { list: () => list() } }))

function memoryStorage(): Storage {
  const values = new Map<string, string>()
  return {
    get length() {
      return values.size
    },
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    key: (index) => [...values.keys()][index] ?? null,
    removeItem: (key) => void values.delete(key),
    setItem: (key, value) => void values.set(key, value),
  }
}

describe('project context store', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage())
    setActivePinia(createPinia())
    list.mockClear()
  })

  it('starts without a hardcoded project when storage is empty', () => {
    const store = useProjectStore()
    expect(store.currentId).toBe('')
    expect(store.current).toBeUndefined()
  })

  it('falls back to the first project returned by the backend', async () => {
    const store = useProjectStore()
    await store.load()
    expect(list).toHaveBeenCalledTimes(1)
    expect(store.currentId).toBe('SP-10001')
    expect(store.current?.name).toBe('甲项目')
  })

  it('selects a project and persists the choice', () => {
    const store = useProjectStore()
    store.select('SP-10002')
    expect(store.currentId).toBe('SP-10002')
    expect(localStorage.getItem('sp_studio_project')).toBe('SP-10002')
  })

  it('restores the persisted project on the next store instance', () => {
    localStorage.setItem('sp_studio_project', 'SP-10002')
    setActivePinia(createPinia())
    expect(useProjectStore().currentId).toBe('SP-10002')
  })
})
