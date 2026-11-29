/**
 * 导入分析的模型适配器：模型可用时以模型结果为准，不可用或结果不合格时降级到规则分析。
 * 适配器只负责“取结构化结果”，写不写工作区由页面决定。
 */
import { analyzeImport, type EntryAnalysis, type ImportedCharacter, type ImportedDraft, type ImportedEvent } from '../entry'

export interface ImportModelPayload {
  level?: EntryAnalysis['level']
  target?: EntryAnalysis['target']
  score?: number
  summary?: string
  characters?: ImportedCharacter[]
  events?: ImportedEvent[]
  drafts?: ImportedDraft[]
}

export interface ImportModel {
  id: string
  label: string
  analyze: (text: string, kind: 'story' | 'script') => Promise<ImportModelPayload | null>
}

export interface ImportAnalysisResult {
  analysis: EntryAnalysis
  source: 'model' | 'rule'
  degraded: boolean
  note: string
}

const registry: ImportModel[] = []

/** 由上层在接入模型后注册；演示环境不注册，因此走规则兜底。 */
export function registerImportModel(model: ImportModel) {
  const index = registry.findIndex((row) => row.id === model.id)
  if (index >= 0) registry[index] = model
  else registry.push(model)
}

export function resolveImportModel(id?: string): ImportModel | null {
  if (!id) return registry.at(-1) ?? null
  return registry.find((row) => row.id === id) ?? null
}

const LEVELS: Array<EntryAnalysis['level']> = ['story', 'episode', 'script']

function validPayload(payload: ImportModelPayload | null): payload is ImportModelPayload {
  if (!payload || typeof payload !== 'object') return false
  const level = payload.level ?? payload.target
  if (level && !LEVELS.includes(level)) return false
  if (payload.characters && !Array.isArray(payload.characters)) return false
  if (payload.events && !Array.isArray(payload.events)) return false
  if (payload.drafts && !Array.isArray(payload.drafts)) return false
  return Boolean(payload.characters?.length || payload.events?.length || payload.drafts?.length)
}

/** 模型结果与规则结果合并：模型负责人物与事件，缺的场次草稿仍用规则补，并注明补了哪些。 */
export function mergeModelAnalysis(base: EntryAnalysis, payload: ImportModelPayload, label: string): EntryAnalysis {
  const drafts = payload.drafts?.length ? payload.drafts : base.drafts
  const characters = payload.characters?.length ? payload.characters : base.characters
  const events = payload.events?.length ? payload.events : base.events
  const filled = [
    payload.drafts?.length ? '' : '场次草稿',
    payload.characters?.length ? '' : '人物',
    payload.events?.length ? '' : '事件',
  ].filter(Boolean)
  return {
    ...base,
    level: payload.level ?? payload.target ?? base.level,
    target: payload.target ?? payload.level ?? base.target,
    score: Math.max(base.score, Math.min(98, Number(payload.score) || 0)),
    summary: payload.summary?.trim() || base.summary,
    drafts,
    characters,
    events,
    source: 'model',
    sourceNote: `${label}${filled.length ? `，${filled.join('、')}回落到规则提取` : ''}`,
  }
}

export async function analyzeImportWithAdapter(
  text: string,
  kind: 'story' | 'script',
  model: ImportModel | null = resolveImportModel(),
): Promise<ImportAnalysisResult> {
  const rule = analyzeImport(text, kind)
  if (!model) {
    return {
      analysis: rule,
      source: 'rule',
      degraded: true,
      note: '未接入导入模型，已按规则分析兜底；接入后同一入口直接换用模型结果。',
    }
  }
  try {
    const payload = await model.analyze(text, kind)
    if (!validPayload(payload)) {
      return {
        analysis: rule,
        source: 'rule',
        degraded: true,
        note: `${model.label}没有返回可用的结构化结果，已回落到规则分析。`,
      }
    }
    return { analysis: mergeModelAnalysis(rule, payload, model.label), source: 'model', degraded: false, note: `${model.label}已返回结构化结果。` }
  } catch (err) {
    return {
      analysis: rule,
      source: 'rule',
      degraded: true,
      note: `${model.label}调用失败（${err instanceof Error ? err.message : '未知错误'}），已回落到规则分析。`,
    }
  }
}
