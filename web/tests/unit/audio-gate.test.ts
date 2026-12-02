import { describe, expect, it } from 'vitest'
import {
  audioAssetBlockReason,
  audioGateSummary,
  dialogueBatchBlockReason,
  expiringSoon,
  extractVoiceProfileId,
  lipSyncBlockReason,
  lipSyncCheckSummary,
  lipSyncConclusionText,
  lipSyncOutputBlockReason,
  parseDateOnly,
  voiceBlockReason,
} from '../../src/composables/audioGate'
import type { Row } from '../../src/services/types.ts'

function row(extra: Row): Row {
  return { ...extra }
}

describe('audioGate', () => {
  const now = new Date(2026, 10, 27)

  it('parses ISO date without timezone drift', () => {
    const date = parseDateOnly('2027-06-30')
    expect(date?.getFullYear()).toBe(2027)
    expect(date?.getMonth()).toBe(5)
    expect(date?.getDate()).toBe(30)
  })

  it('accepts an enabled voice profile with a future expiry', () => {
    const profile = row({ id: 'VO-01', status: '启用', rights: '商用条款已留档', validUntil: '2027-06-30' })
    expect(voiceBlockReason(profile, now)).toBeNull()
  })

  it('blocks an expired voice profile and reports the date', () => {
    const profile = row({ id: 'VO-11', status: '启用', rights: '授权书已留档', validUntil: '2026-10-31' })
    expect(voiceBlockReason(profile, now)).toContain('2026-10-31 到期')
  })

  it('blocks a voice profile that is waiting for rights review', () => {
    const profile = row({ id: 'VO-11', status: '待复核授权到期', rights: '授权书已留档', validUntil: '2027-01-01' })
    expect(voiceBlockReason(profile, now)).toContain('需复核授权')
  })

  it('blocks audio assets with unclear rights', () => {
    const asset = row({ id: 'AU-26015-BGM-03', status: '阻断', rights: '授权不明确 · 阻断交付' })
    expect(audioAssetBlockReason(asset, now)).toContain('已被阻断')
  })

  it('flags entitlements expiring within seven days', () => {
    const asset = row({ id: 'AU-26031-BGM-07', rights: '平台授权', validUntil: '2026-11-30' })
    expect(expiringSoon(asset, now)).toBe(true)
  })

  it('requires pending dialogue targets and an authorized voice', () => {
    const rows = [row({ ep: 17, status: '待生成' }), row({ ep: 17, status: '已通过' })]
    const profile = row({ id: 'VO-01', status: '启用', rights: '商用条款已留档', validUntil: '2027-06-30' })
    expect(dialogueBatchBlockReason(rows, profile, row({ budget: 100, actual: 10 }), [], 'pending', now)).toBeNull()
    expect(dialogueBatchBlockReason(rows, profile, row({ budget: 100, actual: 100 }), [], 'pending', now)).toContain('预算已用 100%')
  })

  it('blocks a subtitle episode that needs rework and a duplicate lip-sync check', () => {
    const subtitles = [row({ ep: 17, status: '需重做' })]
    expect(lipSyncBlockReason(subtitles, [], 17, row({ budget: 100, actual: 10 }))).toContain('字幕未通过校对')
    const passed = [row({ ep: 17, status: '已通过' })]
    const checks = [row({ id: 'c1', code: 'LS-17-01', status: '校验中', submission_no: 1 })]
    expect(lipSyncBlockReason(passed, checks, 17, row({ budget: 100, actual: 10 }))).toContain('LS-17-01')
  })

  it('summarises the latest lip-sync conclusion and its failed shots', () => {
    const checks = [
      row({ code: 'LS-17-01', status: '未通过', submission_no: 1 }),
      row({ code: 'LS-17-02', status: '通过', submission_no: 2 }),
    ]
    const summary = lipSyncCheckSummary(checks)
    expect(summary.latest?.code).toBe('LS-17-02')
    expect(summary.active).toBeNull()
    expect(summary.failed).toBeNull()
    expect(lipSyncConclusionText(checks)).toContain('LS-17-02 · 通过')
  })

  it('blocks output only when the latest conclusion failed', () => {
    const failed = [
      row({
        code: 'LS-17-03',
        status: '未通过',
        submission_no: 3,
        episode_number: 17,
        offset_ms: 120,
        failed_shots: ['E01-S03', 'E01-S07'],
      }),
    ]
    expect(lipSyncOutputBlockReason(failed)).toContain('E01-S03、E01-S07')
    expect(lipSyncOutputBlockReason([])).toBe('')
    const passed = [row({ code: 'LS-17-04', status: '通过', submission_no: 4 })]
    expect(lipSyncOutputBlockReason(passed)).toBe('')
  })

  it('extracts a voice profile id from a shot voice label', () => {
    expect(extractVoiceProfileId('顾沉 · 声音档案 VO-01')).toBe('VO-01')
  })

  it('summarises an audio gate that passes every item', () => {
    const gate = row({
      summary: { episodes: 2, items: 6, passed: 6, failed: 0 },
      by_group: [{ group: '对白齐备', items: 2, passed: 2, failed: 0 }],
      failed: [],
    })
    const summary = audioGateSummary(gate)
    expect(summary.ok).toBe(true)
    expect(summary.headline).toContain('门禁通过')
    expect(summary.groups[0].group).toBe('对白齐备')
    expect(summary.failures).toEqual([])
  })

  it('names the episode and object of every failed gate item', () => {
    const gate = row({
      summary: { episodes: 1, items: 4, passed: 2, failed: 2 },
      failed: [
        row({ episode: 1, object: 'E01-B02 · 林夏', detail: '该句还没有带文件的配音产物' }),
        row({ episode: 1, object: '第 1 集 · 字幕 v1', detail: '冻结时间线里没有字幕轨条目' }),
      ],
    })
    const summary = audioGateSummary(gate)
    expect(summary.ok).toBe(false)
    expect(summary.headline).toContain('2 项需处理')
    expect(summary.failures[0]).toBe('第 1 集 · E01-B02 · 林夏｜该句还没有带文件的配音产物')
    expect(summary.failures[1]).toContain('字幕 v1')
  })
})
