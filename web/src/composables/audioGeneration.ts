/**
 * 配乐与音效的提交口径。
 *
 * 页面上要提前说清两件事，否则用户点了生成才发现超限：一是时长范围，
 * 二是按什么计量。两类能力的边界不同，不能共用一句「默认时长」。
 */
import type { Row } from '../services/types.ts'

export interface AudioGenerationLimit {
  defaultSeconds: number
  maxSeconds: number
  unit: string
}

export const AUDIO_GENERATION_LIMITS: Record<'配乐' | '音效', AudioGenerationLimit> = {
  配乐: { defaultSeconds: 30, maxSeconds: 180, unit: '首' },
  音效: { defaultSeconds: 5, maxSeconds: 30, unit: '条' },
}

export function audioLimitText(kind: '配乐' | '音效'): string {
  const limit = AUDIO_GENERATION_LIMITS[kind]
  return `${kind}默认 ${limit.defaultSeconds} 秒、上限 ${limit.maxSeconds} 秒，按${limit.unit}计量`
}

export function audioLimitsLine(): string {
  return `${audioLimitText('配乐')}；${audioLimitText('音效')}`
}

/** 提交回执里的结论：后端给了就用后端原话，没给才兜底，不覆盖真实原因。 */
export function audioSubmitText(result: Row | null | undefined, kind: '配乐' | '音效'): string {
  const summary = String(result?.summary ?? '').trim()
  if (summary) return summary
  return `已提交${kind}生成，完成后自动写入音频台账`
}

/** 结果落台账后的分类：配乐记「配乐」，音效记「音效」，不混成「合成音频」。 */
export function audioLedgerKind(capability: string): '配乐' | '音效' | '对白' | '' {
  if (capability === 'music_generation') return '配乐'
  if (capability === 'sound_effect') return '音效'
  if (capability === 'tts') return '对白'
  return ''
}
