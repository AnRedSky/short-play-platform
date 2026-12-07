import { beforeEach, describe, expect, it } from 'vitest'
import {
  clearNovelSource,
  readNovelSource,
  saveNovelSource,
  type NovelSourceSnapshot,
} from '../../src/views/workspace/create/domain/novel-source'

class MemoryStorage {
  private data = new Map<string, string>()
  getItem(key: string) {
    return this.data.get(key) ?? null
  }
  setItem(key: string, value: string) {
    this.data.set(key, value)
  }
  removeItem(key: string) {
    this.data.delete(key)
  }
}

const source: NovelSourceSnapshot = {
  fileName: '五章样稿.txt',
  fileType: 'txt',
  charCount: 10,
  mode: 'chapters',
  chapters: [{ no: 1, title: '第一章 雨夜', body: '林晚回到旧城', chars: 6 }],
  importedAt: '2026-12-06T10:00:00.000Z',
  targetEpisodes: '8',
  genre: '都市悬疑',
}

beforeEach(() => {
  globalThis.localStorage = new MemoryStorage() as unknown as Storage
  Object.defineProperty(globalThis, 'indexedDB', { value: undefined, configurable: true })
})

describe('小说原稿本机保存', () => {
  it('数据库不可用时退回本地存储，仍能读回完整章节', async () => {
    const saved = await saveNovelSource('project-1', source)
    expect(saved.ok).toBe(true)
    expect(saved.fallback).toBe(true)
    const read = await readNovelSource('project-1')
    expect(read?.fileName).toBe('五章样稿.txt')
    expect(read?.targetEpisodes).toBe('8')
    expect(read?.chapters[0].body).toBe('林晚回到旧城')
  })

  it('缺少项目编号或空章节时明确返回未保存，不抛异常', async () => {
    expect((await saveNovelSource('', source)).ok).toBe(false)
    expect((await saveNovelSource('project-1', { ...source, chapters: [] })).ok).toBe(false)
  })

  it('按项目隔离，清理后不再返回', async () => {
    await saveNovelSource('project-1', source)
    expect(await readNovelSource('project-2')).toBeNull()
    await clearNovelSource('project-1')
    expect(await readNovelSource('project-1')).toBeNull()
  })
})
