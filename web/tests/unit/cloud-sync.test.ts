import { describe, expect, it } from 'vitest'
import {
  clockLabel,
  cloudSyncLabel,
  hydrateDecision,
  type CloudSnapshot,
} from '../../src/views/workspace/create/domain/cloud-sync'

function snapshot(over: Partial<CloudSnapshot> = {}): CloudSnapshot {
  return {
    content: { story: { oneLine: '皇后重生' } },
    revision: 3,
    updatedAt: '2026-12-05T10:20:00+08:00',
    ...over,
  }
}

describe('工作区内容云端镜像', () => {
  it('本地为空、云端有内容才载入', () => {
    expect(hydrateDecision({}, snapshot())).toBe('load')
  })

  it('云端没有记录时什么都不做', () => {
    expect(hydrateDecision({}, { content: null, revision: 0, updatedAt: null })).toBe('skip')
    expect(hydrateDecision({}, null)).toBe('skip')
    expect(hydrateDecision({}, undefined)).toBe('skip')
  })

  it('云端有版本号但内容是空的，不拿空对象盖本地', () => {
    expect(hydrateDecision({}, snapshot({ content: null }))).toBe('skip')
    expect(hydrateDecision({}, snapshot({ content: {} }))).toBe('skip')
  })

  it('本地已有内容时不自动覆盖，哪怕云端版本更高', () => {
    expect(hydrateDecision({ story: { theme: '复仇' } }, snapshot({ revision: 99 }))).toBe('skip')
  })

  it('状态文案把冲突与失败写成可点的下一步', () => {
    expect(cloudSyncLabel('synced', '10:20', 3)).toContain('第 3 版')
    expect(cloudSyncLabel('synced', '', 0)).toBe('云端已同步')
    expect(cloudSyncLabel('conflict', '', 0)).toContain('点此覆盖')
    expect(cloudSyncLabel('failed', '', 0)).toContain('点此重试')
    expect(cloudSyncLabel('idle', '', 0)).toBe('云端待同步')
  })

  it('云端时间按本机时区显示，不直接截字符串', () => {
    const utc = new Date(2026, 11, 5, 9, 30).toISOString()
    expect(clockLabel(utc)).toBe('09:30')
    expect(clockLabel('2026-12-05T09:30:00+08:00')).toBe('09:30')
  })

  it('时间缺失或格式不认识时不崩，退回空值', () => {
    expect(clockLabel(null)).toBe('')
    expect(clockLabel('')).toBe('')
    expect(clockLabel('不是时间')).toBe('')
  })
})
