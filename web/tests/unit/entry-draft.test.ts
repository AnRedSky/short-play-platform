import { beforeEach, describe, expect, it } from 'vitest'
import {
  clearEntryDraft,
  readEntryDraft,
  saveEntryDraft,
  type EntryDraft,
} from '../../src/views/workspace/create/domain/entry-draft'
import { readEpisodeBoard } from '../../src/views/workspace/create/domain/episode-plan'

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

const draft: EntryDraft = {
  method: 'adapt',
  oneLine: '',
  synopsis: '开篇就有一个人站在雨里等一封不会来的信。',
  genre: '都市悬疑',
  episodes: '12',
  updatedAt: '2026-12-06T10:00:00.000Z',
}

beforeEach(() => {
  globalThis.localStorage = new MemoryStorage() as unknown as Storage
})

describe('创作入口草稿', () => {
  it('保存后能按账号与项目恢复', () => {
    saveEntryDraft('user-a', 'project-1', draft)
    expect(readEntryDraft('user-a', 'project-1')).toMatchObject({
      method: 'adapt',
      episodes: '12',
      genre: '都市悬疑',
    })
  })

  it('账号与项目之间互不串', () => {
    saveEntryDraft('user-a', 'project-1', draft)
    expect(readEntryDraft('user-b', 'project-1')).toBeNull()
    expect(readEntryDraft('user-a', 'project-2')).toBeNull()
  })

  it('提交成功后清除，不留下重复草稿', () => {
    saveEntryDraft('user-a', 'project-1', draft)
    clearEntryDraft('user-a', 'project-1')
    expect(readEntryDraft('user-a', 'project-1')).toBeNull()
  })

  it('损坏或结构不符的数据直接丢弃', () => {
    localStorage.setItem('sp_entry_draft_v1:user-a:project-1', '{bad json')
    expect(readEntryDraft('user-a', 'project-1')).toBeNull()
    localStorage.setItem('sp_entry_draft_v1:user-a:project-1', JSON.stringify({ method: 'unknown' }))
    expect(readEntryDraft('user-a', 'project-1')).toBeNull()
  })
})

describe('目标集数', () => {
  const content = {
    story: { targetEpisodes: '20', oneLine: '一个被停职的记者回到旧城查失踪案。' },
  }

  it('没有已存集纲行时按目标集数补规划行', () => {
    const rows = readEpisodeBoard(content, [], 4)
    expect(rows).toHaveLength(20)
    expect(rows[19].no).toBe(20)
  })

  it('已有集纲行时保持原行数，不凭空补行', () => {
    const rows = readEpisodeBoard(
      { ...content, 'episode.board': { items: JSON.stringify([{ no: 1, title: '第一集' }, { no: 2, title: '第二集' }]) } },
      [],
      4,
    )
    expect(rows).toHaveLength(2)
  })
})
