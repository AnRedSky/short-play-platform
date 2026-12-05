import { describe, expect, it } from 'vitest'
import { scriptTrack, scriptTrackNextLabel } from '../../src/views/workspace/create/domain/script-progress'

describe('分集剧本推进轨道', () => {
  it('已写四集缺第五集时，下一待写落在第一个空档', () => {
    const track = scriptTrack({ total: 20, written: [1, 2, 3, 5], ep: 3 })
    expect(track.writtenCount).toBe(4)
    expect(track.missingCount).toBe(16)
    expect(track.nextNo).toBe(4)
    expect(track.currentWritten).toBe(true)
    expect(track.complete).toBe(false)
  })

  it('停在待写集上时，按钮说明本集待写而不是催着跳走', () => {
    const track = scriptTrack({ total: 20, written: [1, 2, 3], ep: 4 })
    expect(track.nextNo).toBe(4)
    expect(track.currentWritten).toBe(false)
    expect(scriptTrackNextLabel(track, 4)).toBe('本集待写')
    expect(scriptTrackNextLabel(track, 2)).toBe('去第 4 集')
  })

  it('全剧写完时给出结论且不再指向任何集', () => {
    const track = scriptTrack({ total: 3, written: [1, 2, 3], ep: 3 })
    expect(track.complete).toBe(true)
    expect(track.nextNo).toBe(0)
    expect(track.missingCount).toBe(0)
    expect(scriptTrackNextLabel(track, 3)).toBe('全剧已写完')
  })

  it('超出全剧集数的正文不参与轨道，避免集数被写多时虚高', () => {
    const track = scriptTrack({ total: 3, written: [1, 2, 7], ep: 1 })
    expect(track.written).toEqual([1, 2])
    expect(track.nextNo).toBe(3)
    expect(track.writtenCount).toBe(2)
  })
})
