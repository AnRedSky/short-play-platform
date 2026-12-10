/**
 * 任务行口径：后端回英文状态码与拆开的计数字段，页面必须换成中文与可读文案；
 * 重试门禁读的旧键也要一并补上，否则「已重试到上限」会被算成 0 次。
 */

import { describe, expect, it } from 'vitest'

import {
  capabilityText,
  fallbackNote,
  normalizeTaskRow,
  taskStatusText,
} from '../../src/composables/taskRow'
import { taskRetryBlockReason } from '../../src/composables/taskGate'

describe('任务行口径', () => {
  it('把后端状态码换成中文，未知状态原样保留', () => {
    expect(taskStatusText('queued')).toBe('排队中')
    expect(taskStatusText('retry_wait')).toBe('等待重试')
    expect(taskStatusText('cancelled')).toBe('已取消')
    expect(taskStatusText('')).toBe('—')
    expect(taskStatusText('mystery')).toBe('mystery')
  })

  it('能力族码换中文，避免页面出现英文编码', () => {
    expect(capabilityText('video.generate')).toBe('视频生成')
    expect(capabilityText('media.render')).toBe('合成与转码')
    expect(capabilityText(null)).toBe('—')
  })

  it('尝试次数与创建时间合成可读列，原文状态留在 raw_status', () => {
    const row = normalizeTaskRow({
      id: 'T-1',
      status: 'failed',
      capability: 'video.generate',
      attempt_count: 2,
      max_attempts: 3,
      created_at: '2026-12-03T11:42:17.303681+00:00',
      error_message: '供应商超时',
    })
    expect(row.status).toBe('失败')
    expect(row.raw_status).toBe('failed')
    expect(row.capability_label).toBe('视频生成')
    expect(row.attempt_text).toBe('2 / 3')
    expect(String(row.created_text)).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)
  })

  it('补上重试门禁读的旧键，达到上限后必须阻断', () => {
    const row = normalizeTaskRow({
      id: 'T-2',
      status: 'failed',
      attempt_count: 3,
      max_attempts: 3,
      error_message: '上游返回 500',
      created_at: '2026-12-03T11:42:17+00:00',
    })
    expect(row.attempt).toBe(3)
    expect(row.maxAttempts).toBe(3)
    expect(row.failReason).toBe('上游返回 500')
    expect(taskRetryBlockReason(row)).toContain('达到上限')
  })

  it('失败但未到上限的任务可以被重试', () => {
    const row = normalizeTaskRow({
      id: 'T-3',
      status: 'failed',
      attempt_count: 1,
      max_attempts: 3,
      error_message: '供应商超时',
      created_at: '2026-12-03T11:42:17+00:00',
    })
    expect(taskRetryBlockReason(row)).toBe('')
  })

  it('降级留痕写清换到了哪个模型，没降级过就留空', () => {
    const row = normalizeTaskRow({
      id: 'T-4',
      status: 'succeeded',
      attempt_count: 2,
      max_attempts: 3,
      request_payload: {
        fallback_history: [
          {
            from: { provider: 'p1', model: 'text-main' },
            to: { provider: 'p2', model: 'text-backup' },
            at: '2026-12-03T11:42:17+00:00',
          },
        ],
      },
    })
    expect(row.fallback_note).toBe('已降级至 text-backup')
    expect(fallbackNote({})).toBe('')
    expect(fallbackNote({ request_payload: { fallback_history: [] } })).toBe('')
  })
})
