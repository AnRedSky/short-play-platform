import { describe, expect, it } from 'vitest'
import type { Row } from '../../src/services/types.ts'
import { capabilitySubmitBlockReason } from '../../src/composables/modelGate'
import { formatBytes, policyHint, uploadBlockReason, type UploadPolicy } from '../../src/composables/uploadGuard'

const policy: UploadPolicy = {
  allowedExtensions: ['.png', '.mp4', '.txt'],
  allowedTypes: [],
  maxBytes: 10 * 1024 * 1024,
  quotaBytes: 100 * 1024 * 1024,
  typeErrorHint: '允许的类型：.png、.mp4、.txt',
  directUploadTtlMinutes: 15,
}

describe('uploadGuard', () => {
  it('放行白名单内的文件', () => {
    expect(uploadBlockReason({ name: 'frame.png', size: 2048 }, policy)).toBe('')
  })

  it('拒绝非白名单扩展名并给出允许清单', () => {
    const reason = uploadBlockReason({ name: 'payload.exe', size: 10 }, policy)
    expect(reason).toContain('不支持的文件类型')
    expect(reason).toContain('.png')
  })

  it('拒绝没有扩展名的文件', () => {
    expect(uploadBlockReason({ name: 'README', size: 10 }, policy)).toContain('无扩展名')
  })

  it('超过单文件上限时说明上限与压缩建议', () => {
    const reason = uploadBlockReason({ name: 'take.mp4', size: 20 * 1024 * 1024 }, policy)
    expect(reason).toContain('超过单文件上限')
    expect(reason).toContain('压缩')
  })

  it('项目剩余空间不足时按剩余量提示', () => {
    const reason = uploadBlockReason(
      { name: 'frame.png', size: 6 * 1024 * 1024 },
      policy,
      96 * 1024 * 1024,
    )
    expect(reason).toContain('剩余空间')
  })

  it('空文件被拒绝', () => {
    expect(uploadBlockReason({ name: 'frame.png', size: 0 }, policy)).toContain('文件内容为空')
  })

  it('提示文案包含类型与单文件上限', () => {
    const hint = policyHint(policy)
    expect(hint).toContain('.png')
    expect(hint).toContain('单个文件不超过')
  })

  it('体积换算可读', () => {
    expect(formatBytes(0)).toBe('0 兆')
    expect(formatBytes(2 * 1024 * 1024 * 1024)).toContain('吉')
  })
})

describe('capabilitySubmitBlockReason', () => {
  it('已集成能力放行', () => {
    const capability: Row = { cap: '文本生成', code: 'text_generation', implemented: true }
    expect(capabilitySubmitBlockReason(capability)).toBe('')
  })

  it('未集成能力按后端口径拒绝并说明原因', () => {
    const capability: Row = {
      cap: '语音识别',
      code: 'asr',
      implemented: false,
      submit_hint: '该能力尚未接入适配器，提交会被拒绝；不会降级到其他能力执行',
    }
    const reason = capabilitySubmitBlockReason(capability)
    expect(reason).toContain('尚未接入适配器')
    expect(reason).toContain('不会降级')
  })

  it('缺少能力字典记录时明确说明', () => {
    expect(capabilitySubmitBlockReason(undefined)).toContain('不在能力字典')
  })
})
