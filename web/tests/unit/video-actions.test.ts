import { describe, expect, it } from 'vitest'
import {
  canPause,
  canPickCandidate,
  canRetry,
  latestTaskText,
  shotPrompt,
} from '../../src/views/workspace/create/domain/video-actions'

describe('视频阶段动作判定', () => {
  it('只有排队中与执行中的任务可暂停', () => {
    expect(canPause('排队中')).toBe(true)
    expect(canPause('执行中')).toBe(true)
    expect(canPause('已完成')).toBe(false)
    expect(canPause('失败')).toBe(false)
    expect(canPause(undefined)).toBe(false)
  })

  it('只有失败与取消的任务可重试', () => {
    expect(canRetry('失败')).toBe(true)
    expect(canRetry('已取消')).toBe(true)
    expect(canRetry('已完成')).toBe(false)
    expect(canRetry('执行中')).toBe(false)
  })

  it('候选要同时满足「可选中」与「未选中」', () => {
    expect(canPickCandidate({ selectable: true, selected: false })).toBe(true)
    expect(canPickCandidate({ selectable: true, selected: true })).toBe(false)
    expect(canPickCandidate({ selectable: false, selected: false })).toBe(false)
  })

  it('提示词按镜头提示词、描述、兜底三级取', () => {
    expect(shotPrompt({ prompt: '雨夜街口推镜' })).toBe('雨夜街口推镜')
    expect(shotPrompt({ prompt: '  ', desc: '主角回望' })).toBe('主角回望')
    expect(shotPrompt({ description: '空镜' })).toBe('空镜')
    expect(shotPrompt(undefined)).toBe('按分镜提示词生成镜头画面')
  })

  it('最近任务没有记录时明确说未生成', () => {
    expect(latestTaskText({ latest_task: null })).toBe('未生成')
    expect(latestTaskText({ latest_task: { status: 'failed' } })).toBe('失败')
    expect(latestTaskText({ latest_task: { status: 'succeeded' } })).toBe('已完成')
    expect(latestTaskText({ latest_task: { status: 'running' } })).toBe('进行中')
  })
})
