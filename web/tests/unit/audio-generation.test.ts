import { describe, expect, it } from 'vitest'
import {
  AUDIO_GENERATION_LIMITS,
  audioLedgerKind,
  audioLimitText,
  audioLimitsLine,
  audioSubmitText,
} from '../../src/composables/audioGeneration'

describe('配乐与音效的提交口径', () => {
  it('两类能力的时长边界不共用', () => {
    expect(AUDIO_GENERATION_LIMITS['配乐']).toEqual({ defaultSeconds: 30, maxSeconds: 180, unit: '首' })
    expect(AUDIO_GENERATION_LIMITS['音效']).toEqual({ defaultSeconds: 5, maxSeconds: 30, unit: '条' })
    expect(audioLimitText('配乐')).toContain('上限 180 秒')
    expect(audioLimitText('音效')).toContain('上限 30 秒')
    expect(audioLimitsLine()).toContain('按首计量')
    expect(audioLimitsLine()).toContain('按条计量')
  })

  it('提交结论优先用后端原话，后端缺省才兜底', () => {
    expect(audioSubmitText({ summary: '已提交配乐生成：30 秒，按首计量' }, '配乐')).toBe(
      '已提交配乐生成：30 秒，按首计量',
    )
    expect(audioSubmitText(null, '音效')).toContain('已提交音效生成')
  })

  it('生成结果按能力落对应台账分类', () => {
    expect(audioLedgerKind('music_generation')).toBe('配乐')
    expect(audioLedgerKind('sound_effect')).toBe('音效')
    expect(audioLedgerKind('tts')).toBe('对白')
    expect(audioLedgerKind('video_generation')).toBe('')
  })
})
