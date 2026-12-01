/**
 * S3·WSP-03：工作台本地工作区的写入回读与旧缓存迁移。
 *
 * 本地数据层是断网续写的底座：写入必须能原样读回；升级前散在三个键里的草稿要在首次
 * 读取时并进新键并清掉旧键，否则同一份数据会长期存在两套；坏数据不得把页面打挂。
 */
import { beforeEach, describe, expect, it } from 'vitest'

import {
  clearLegacyKeys,
  loadWorkspace,
  readLines,
  readSection,
  saveWorkspace,
  writeLines,
  writeSection,
} from '../../src/views/workspace/create/model'

const WORKSPACE_KEY = 'sp_script_workspace_v2'
const LEGACY_ENTRY_KEY = 'sp_create_entries_v1'
const LEGACY_CHOICE_KEY = 'sp_create_entry_choices_v1'
const LEGACY_CONTENT_KEY = 'sp_create_content_v1'
const OBSOLETE_KEY = 'sp_create_templates_v1'

function installStorage() {
  const store = new Map<string, string>()
  const storage = {
    getItem: (key: string) => (store.has(key) ? (store.get(key) as string) : null),
    setItem: (key: string, value: string) => {
      store.set(key, String(value))
    },
    removeItem: (key: string) => {
      store.delete(key)
    },
    clear: () => store.clear(),
    key: (index: number) => Array.from(store.keys())[index] ?? null,
    get length() {
      return store.size
    },
  }
  Object.defineProperty(globalThis, 'localStorage', {
    value: storage,
    configurable: true,
    writable: true,
  })
  return store
}

describe('工作台本地工作区', () => {
  let store: Map<string, string>

  beforeEach(() => {
    store = installStorage()
  })

  it('写入后能原样读回', () => {
    saveWorkspace({
      projectId: 'p1',
      entry: 'script',
      choice: 'adapt',
      content: { opening: { hook: '雨夜入店' }, episode: { items: '第一集\n第二集' } },
    })

    const loaded = loadWorkspace('p1')

    expect(loaded).not.toBeNull()
    expect(loaded?.version).toBe(2)
    expect(loaded?.entry).toBe('script')
    expect(loaded?.choice).toBe('adapt')
    expect(loaded?.content.opening.hook).toBe('雨夜入店')
    expect(readLines(loaded?.content ?? {}, 'episode')).toEqual(['第一集', '第二集'])
  })

  it('再次保存同一项目时覆盖而不是新增一份', () => {
    saveWorkspace({ projectId: 'p1', entry: 'idea', choice: 'spark', content: {} })
    saveWorkspace({ projectId: 'p1', entry: 'script', choice: 'adapt', content: {} })

    const all = JSON.parse(store.get(WORKSPACE_KEY) ?? '{}') as Record<string, unknown>

    expect(Object.keys(all)).toEqual(['p1'])
    expect(loadWorkspace('p1')?.entry).toBe('script')
  })

  it('升级后旧缓存被并入新键并清理', () => {
    store.set(LEGACY_ENTRY_KEY, JSON.stringify({ p2: 'script' }))
    store.set(LEGACY_CHOICE_KEY, JSON.stringify({ p2: 'adapt' }))
    store.set(LEGACY_CONTENT_KEY, JSON.stringify({ p2: { opening: { hook: '旧稿开头' } } }))
    store.set(OBSOLETE_KEY, JSON.stringify({ anything: true }))

    const loaded = loadWorkspace('p2')

    expect(loaded?.entry).toBe('script')
    expect(loaded?.choice).toBe('adapt')
    expect(loaded?.content.opening.hook).toBe('旧稿开头')
    expect(store.get(LEGACY_ENTRY_KEY)).toBeUndefined()
    expect(store.get(LEGACY_CHOICE_KEY)).toBeUndefined()
    expect(store.get(LEGACY_CONTENT_KEY)).toBeUndefined()
    expect(store.get(OBSOLETE_KEY)).toBeUndefined()
    expect(store.get(WORKSPACE_KEY)).toContain('p2')
  })

  it('没有任何本地数据时返回空而不建壳', () => {
    expect(loadWorkspace('p3')).toBeNull()
    expect(store.get(WORKSPACE_KEY)).toBeUndefined()
  })

  it('本地数据损坏时回退为空而不抛错', () => {
    store.set(WORKSPACE_KEY, '{不是合法 JSON')

    expect(loadWorkspace('p4')).toBeNull()
  })

  it('清理旧键是幂等的', () => {
    store.set(LEGACY_ENTRY_KEY, JSON.stringify({ p5: 'idea' }))

    clearLegacyKeys()
    clearLegacyKeys()

    expect(store.get(LEGACY_ENTRY_KEY)).toBeUndefined()
  })

  it('段落读写按栏目增量合并', () => {
    let content = writeSection({}, 'opening', { hook: '雨夜' })
    content = writeSection(content, 'opening', { turn: '最后一本' })

    expect(readSection(content, 'opening')).toEqual({ hook: '雨夜', turn: '最后一本' })
    expect(readSection(content, 'missing')).toEqual({})

    const withLines = writeLines(content, 'beats', ['进门', '翻书', '买下'])
    expect(readLines(withLines, 'beats')).toEqual(['进门', '翻书', '买下'])
  })
})
