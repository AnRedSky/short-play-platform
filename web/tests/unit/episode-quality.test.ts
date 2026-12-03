import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { toEpisodeRow } from '../../src/services/post/contract'
import { qualityResultLabel } from '../../src/composables/qualityResult'
import { episodeOutputBlockReason } from '../../src/composables/postGate'

const page = readFileSync(resolve(__dirname, '../../src/views/post/episodes/index.vue'), 'utf8')

describe('分集质检列取数', () => {
  it('接口回的空结论按「未开始」显示，不冒充通过', () => {
    const row = toEpisodeRow({ id: 'EP-1', episode_number: 1, qc: null })
    expect(row.qc).toBe('未开始')
    expect(row.qcAt).toBe('')
  })

  it('接口回的真实结论原样带到行上，并带上报告时间', () => {
    const row = toEpisodeRow({
      id: 'EP-1',
      episode_number: 1,
      qc: 'FAIL',
      qcAt: '2026-12-03 11:40',
    })
    expect(row.qc).toBe('FAIL')
    expect(row.qcAt).toBe('2026-12-03 11:40')
  })

  it('结论代码在界面上说中文', () => {
    expect(qualityResultLabel('PASS')).toBe('通过')
    expect(qualityResultLabel('REVIEW_REQUIRED')).toBe('待复核')
    expect(qualityResultLabel('FAIL')).toBe('未通过')
    expect(qualityResultLabel('未开始')).toBe('未开始')
  })

  it('输出阻断说明不再把英文代码摆给用户看', () => {
    const reason = episodeOutputBlockReason({ no: 3, qc: 'REVIEW_REQUIRED' }, null)
    expect(reason).toContain('待复核')
    expect(reason).not.toContain('REVIEW_REQUIRED')
  })

  it('表前口径说明写清质检取的是最新一份单集级报告', () => {
    expect(page).toContain('质检取该集最新一份单集级报告')
    expect(page).toContain('一集都没跑过才显示「未开始」')
  })

  it('抽屉里的质检结论走中文映射，并标出报告时间', () => {
    expect(page).toContain('qualityResultLabel(activeEpisode.qc)')
    expect(page).toContain('activeEpisode.qcAt')
  })
})
