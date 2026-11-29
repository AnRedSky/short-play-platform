import { describe, expect, it } from 'vitest'
import {
  analyzeImportWithAdapter,
  mergeModelAnalysis,
  registerImportModel,
  resolveImportModel,
  type ImportModel,
} from '../../src/views/workspace/create/domain/import-adapter'
import { analyzeImport } from '../../src/views/workspace/create/entry'

const text = `第 1 集
场次 1 旧邮局 内景 夜
顾沉：第三封信不在这里。
苏眠：你早就知道。
顾沉：知道和说出来是两回事。
苏眠：那就把回执给我。
场次 2 邮局后门 外景 夜
顾沉：别跟着我。
苏眠：我只问到今晚。
第 2 集
场次 1 值班室 内景 清晨
顾沉：昨晚有人进过柜台。
苏眠：不是我。
顾沉：回执上有你的指纹。
苏眠：那就查。`

describe('导入分析适配器', () => {
  it('未注册模型时按规则分析兜底，并说明降级原因', async () => {
    const result = await analyzeImportWithAdapter(text, 'script', null)
    expect(result.source).toBe('rule')
    expect(result.degraded).toBe(true)
    expect(result.note).toContain('未接入导入模型')
    expect(result.analysis.source).toBe('rule')
    expect(result.analysis.characters.length).toBeGreaterThan(0)
    expect(result.analysis.events.length).toBeGreaterThan(0)
  })

  it('模型可用时以模型结果为准，缺的部分回落规则并注明', async () => {
    const model: ImportModel = {
      id: 'demo-model',
      label: '演示模型',
      analyze: async () => ({
        characters: [{ name: '顾沉', role: '主要说话人', note: '模型识别' }],
        events: [{ ep: 1, title: '柜台对峙', summary: '顾沉拒绝交出回执' }],
      }),
    }
    const result = await analyzeImportWithAdapter(text, 'script', model)
    expect(result.source).toBe('model')
    expect(result.degraded).toBe(false)
    expect(result.analysis.characters[0].note).toBe('模型识别')
    expect(result.analysis.sourceNote).toContain('场次草稿回落到规则提取')
    expect(result.analysis.drafts.length).toBeGreaterThan(0)
  })

  it('模型返回空结构或抛错时都回落规则，不把坏结果写进分析', async () => {
    const empty = await analyzeImportWithAdapter(text, 'script', { id: 'empty', label: '空模型', analyze: async () => ({}) })
    expect(empty.source).toBe('rule')
    expect(empty.note).toContain('没有返回可用的结构化结果')

    const broken = await analyzeImportWithAdapter(text, 'script', {
      id: 'broken',
      label: '故障模型',
      analyze: async () => {
        throw new Error('接口超时')
      },
    })
    expect(broken.source).toBe('rule')
    expect(broken.note).toContain('接口超时')
  })

  it('注册后可解析到最后一个模型，合并只补齐缺的字段', () => {
    registerImportModel({ id: 'm1', label: '模型一', analyze: async () => null })
    const second: ImportModel = { id: 'm2', label: '模型二', analyze: async () => null }
    registerImportModel(second)
    expect(resolveImportModel()?.id).toBe('m2')
    expect(resolveImportModel('m1')?.label).toBe('模型一')

    const base = analyzeImport(text, 'script')
    const merged = mergeModelAnalysis(base, { summary: '模型摘要', events: [{ ep: 1, title: '对峙', summary: '模型事件' }] }, '模型二')
    expect(merged.summary).toBe('模型摘要')
    expect(merged.events[0].title).toBe('对峙')
    expect(merged.characters.length).toBe(base.characters.length)
    expect(merged.source).toBe('model')
  })
})
