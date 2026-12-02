import { describe, expect, it, vi } from 'vitest'
import { audioApi, audioPlaybackApi } from '../../src/services/audio'
import { workbenchApi } from '../../src/services/workbench'
import {
  auditionHint,
  canAudition,
  canResynthesize,
  canSaveLine,
  diffSummaryText,
  diffTone,
  subtitleNotice,
  synthStatusText,
} from '../../src/views/workspace/create/domain/voice-actions'

const row = (extra: Record<string, unknown> = {}) => ({
  id: 'E01-B02',
  ref: 'E01-B02',
  speaker: '林夏',
  text: '这封信不是我写的。',
  profile: { code: 'VP-001', timbre: '清冷女声', blocked: false },
  auditionAssetId: '',
  task: null as unknown,
  ...extra,
})

describe('对白试听与重配的放行条件', () => {
  it('没有合成产物就不能试听，并说明该先重配', () => {
    expect(canAudition(row())).toBe(false)
    expect(auditionHint(row())).toBe('尚未合成，先重配生成')
  })

  it('产物已入台账才可试听，且不再提示重配', () => {
    const voiced = row({ auditionAssetId: 'asset-1' })
    expect(canAudition(voiced)).toBe(true)
    expect(auditionHint(voiced)).toContain('可试听')
  })

  it('缺音色档案或授权到期都不许重配，并说明缺什么', () => {
    expect(canResynthesize(row({ profile: null }))).toBe(false)
    expect(auditionHint(row({ profile: null }))).toBe('该角色还没有启用的音色档案')
    const expired = row({ profile: { code: 'VP-001', blocked: true } })
    expect(canResynthesize(expired)).toBe(false)
    expect(auditionHint(expired)).toBe('音色授权已到期，先续期再重配')
  })

  it('空台词不许重配，合成失败给出后端原文', () => {
    expect(canResynthesize(row({ text: '   ' }))).toBe(false)
    const failed = row({ task: { status: 'failed', error: '供应商未配置' } })
    expect(synthStatusText(failed)).toBe('合成失败：供应商未配置')
    expect(auditionHint(failed)).toContain('供应商未配置')
  })

  it('进行中的状态按后端口径翻译，不自行编进度', () => {
    expect(synthStatusText(row())).toBe('未合成')
    expect(synthStatusText(row({ task: { status: 'running' } }))).toBe('合成中')
    expect(synthStatusText(row({ task: { status: 'cancelled' } }))).toBe('已取消')
  })
})

describe('字幕校对提示与保存条件', () => {
  it('没有字幕时提示先生成，过期时给出过期原因', () => {
    expect(subtitleNotice(null)).toContain('还没有字幕版本')
    expect(
      subtitleNotice({ version: 'v1', stale: true, staleReason: '台词已更新到第 2 版' }),
    ).toBe('台词已更新到第 2 版')
    expect(subtitleNotice({ version: 'v2', stale: false, sourceVersion: 3 })).toContain('第 3 版')
  })

  it('过期原因与同版版本号按后端下发的字段读', () => {
    expect(
      subtitleNotice({ version: 'v1', stale: true, stale_reason: '台词已更新到第 2 版' }),
    ).toBe('台词已更新到第 2 版')
    expect(
      subtitleNotice({ version: 'v2', stale: false, source_script_version_number: 3 }),
    ).toContain('第 3 版')
    expect(
      subtitleNotice({
        version: 'v2',
        stale: false,
        source_script_version_number: 3,
        status: '待校对',
      }),
    ).toContain('待校对（配音完成后自动生成）')
  })

  it('改字或改时间才可保存，空文本与倒挂时间一律拦下', () => {
    const line = { text: '这封信不是我写的。', startMs: 0, endMs: 0 }
    expect(canSaveLine(line, { text: '这封信不是我写的。', startMs: 0, endMs: 0 })).toBe(false)
    expect(canSaveLine(line, { text: '这封信不是我写的！', startMs: 0, endMs: 0 })).toBe(true)
    expect(canSaveLine(line, { text: '   ', startMs: 0, endMs: 0 })).toBe(false)
    expect(canSaveLine(line, { text: '同一句', startMs: 5000, endMs: 1000 })).toBe(false)
  })
})

describe('字幕与台词差异', () => {
  it('先给结论再给四类计数', () => {
    expect(diffSummaryText(null)).toBe('尚未比对')
    expect(diffSummaryText({ changed: 0, summary: {} })).toContain('逐句一致')
    expect(
      diffSummaryText({ changed: 3, summary: { 新增: 1, 删除: 1, 改写: 1, 一致: 0 } }),
    ).toBe('新增 1 句 · 删除 1 句 · 改写 1 句')
  })

  it('差异类型对应到四种展示语气', () => {
    expect(diffTone('新增')).toBe('added')
    expect(diffTone('删除')).toBe('removed')
    expect(diffTone('改写')).toBe('changed')
    expect(diffTone('一致')).toBe('same')
    expect(diffTone(undefined)).toBe('same')
  })

  it('差异与重生成同样只走适配层', async () => {
    vi.spyOn(audioApi, 'subtitleDiff').mockResolvedValue({ items: [] } as never)
    vi.spyOn(audioApi, 'regenerateSubtitle').mockResolvedValue({ track: {} } as never)

    await workbenchApi.subtitleDiff('track-1')
    await workbenchApi.regenerateSubtitle('track-1')

    expect(audioApi.subtitleDiff).toHaveBeenCalledWith('track-1')
    expect(audioApi.regenerateSubtitle).toHaveBeenCalledWith('track-1')
  })
})

describe('配音阶段经适配层落到服务', () => {
  it('聚合读取、重配、试听与字幕落库都只走一条入口', async () => {
    vi.spyOn(audioApi, 'voiceStage').mockResolvedValue({ dialogues: [] } as never)
    vi.spyOn(audioApi, 'resynthesize').mockResolvedValue({ id: 'T-1' } as never)
    vi.spyOn(audioPlaybackApi, 'signedUrl').mockResolvedValue({ url: 'https://x/a.mp3' } as never)
    vi.spyOn(audioApi, 'updateSubtitleLine').mockResolvedValue({ track: {} } as never)
    vi.spyOn(audioApi, 'snapshotSubtitle').mockResolvedValue({ track: {} } as never)

    await workbenchApi.voiceStage('P1', 2)
    await workbenchApi.resynthesizeDialogue('P1', {
      dialogueRef: 'E02-B03',
      text: '可它写的是你的名字。',
      voiceProfile: 'VP-001',
      episode: 2,
    })
    await workbenchApi.auditionUrl('asset-1')
    await workbenchApi.saveSubtitleLine('track-1', 3, { text: '改过的字', startMs: 10, endMs: 20 })
    await workbenchApi.snapshotSubtitle('track-1')

    expect(audioApi.voiceStage).toHaveBeenCalledWith('P1', 2)
    expect(audioApi.resynthesize).toHaveBeenCalledWith('P1', {
      dialogueRef: 'E02-B03',
      text: '可它写的是你的名字。',
      voiceProfile: 'VP-001',
      episode: 2,
    })
    expect(audioPlaybackApi.signedUrl).toHaveBeenCalledWith('asset-1')
    expect(audioApi.updateSubtitleLine).toHaveBeenCalledWith('track-1', 3, {
      text: '改过的字',
      startMs: 10,
      endMs: 20,
    })
    expect(audioApi.snapshotSubtitle).toHaveBeenCalledWith('track-1')
  })
})
