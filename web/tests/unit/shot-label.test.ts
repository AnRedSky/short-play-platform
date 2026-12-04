import { describe, expect, it } from 'vitest'
import { shotLabel, shotScene } from '../../src/composables/shotLabel'

describe('镜头标签', () => {
  it('场号与镜头号齐备时合写', () => {
    expect(shotLabel({ scene: '01', no: 'SH-01' })).toBe('01-SH-01')
  })

  it('缺场号时只给镜头号，不出现 undefined', () => {
    expect(shotLabel({ no: 'SH-01' })).toBe('SH-01')
    expect(shotLabel({ scene: '', no: 'SH-02' })).toBe('SH-02')
  })

  it('缺镜头号时只给场号', () => {
    expect(shotLabel({ scene: '02' })).toBe('02')
  })

  it('兼容任务对象的 shot 字段', () => {
    expect(shotLabel({ scene: '03', shot: 'SH-07' })).toBe('03-SH-07')
  })

  it('两者都缺时回退到调用方给的占位文案', () => {
    expect(shotLabel({})).toBe('镜头')
    expect(shotLabel(null)).toBe('镜头')
    expect(shotLabel({}, '任务未关联镜头')).toBe('任务未关联镜头')
  })

  it('场号单独取用时缺省为空串', () => {
    expect(shotScene({ scene: '01', no: 'SH-01' })).toBe('01')
    expect(shotScene({ no: 'SH-01' })).toBe('')
    expect(shotScene(undefined)).toBe('')
  })
})
