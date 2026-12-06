import { describe, expect, it } from 'vitest'
import {
  VERSION_LEDGER_KEY,
  mergeVersions,
  readCloudVersions,
  withVersionLedger,
  withoutVersionLedger,
  type ScriptVersionRecord,
} from '../../src/views/workspace/create/versions'

function record(id: string, name: string, content: Record<string, unknown> = {}): ScriptVersionRecord {
  return {
    id,
    name,
    reason: '测试',
    at: `2026/12/6 18:0${id.slice(-1)}:00`,
    by: '测试账号',
    content: content as ScriptVersionRecord['content'],
    episodes: 4,
    reviewed: 4,
    note: '测试快照',
  }
}

describe('版本账本随项目内容同步', () => {
  it('写入账本时剥掉快照里的旧账本，读回不递归', () => {
    const nested = { [VERSION_LEDGER_KEY]: { items: '[]' }, 'script.1': { doc: '{}' } }
    const next = withVersionLedger({ 'story': { mainline: '主线' } }, [record('SVR-1', '第一版', nested)])
    expect(next['story']).toEqual({ mainline: '主线' })
    const rows = readCloudVersions(next)
    expect(rows).toHaveLength(1)
    expect(rows[0].name).toBe('第一版')
    expect(VERSION_LEDGER_KEY in rows[0].content).toBe(false)
    expect(rows[0].content['script.1']).toEqual({ doc: '{}' })
  })

  it('云端只带最近六份，本机记录优先合并', () => {
    const many = Array.from({ length: 8 }, (_, index) => record(`SVR-${index + 1}`, `第 ${index + 1} 版`))
    const next = withVersionLedger({}, many)
    expect(readCloudVersions(next)).toHaveLength(6)
    const local = [record('SVR-8', '本机第八版'), record('SVR-9', '本机第九版')]
    const merged = mergeVersions(local, readCloudVersions(next))
    expect(merged[0].name).toBe('本机第八版')
    expect(merged.filter((row) => row.id === 'SVR-8')).toHaveLength(1)
    expect(merged.some((row) => row.id === 'SVR-9')).toBe(true)
  })

  it('剥账本不修改原内容', () => {
    const content = { [VERSION_LEDGER_KEY]: { items: '[]' }, 'story': { mainline: '主线' } }
    const clean = withoutVersionLedger(content)
    expect(VERSION_LEDGER_KEY in content).toBe(true)
    expect(VERSION_LEDGER_KEY in clean).toBe(false)
  })
})
