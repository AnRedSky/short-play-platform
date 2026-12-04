import type { Row } from '../services/types.ts'
import { qualityResultLabel } from './qualityResult'
import { budgetText, budgetUsedUp } from './videoGate'

/** 单集时间线优先按版本匹配；找不到时退回同集最新记录，避免把缺版本误判为已合成。 */
export function findEpisodeTimeline(episode: Row, timelines: Row[]): Row | null {
  const ep = Number(episode.no ?? episode.ep)
  const version = String(episode.timeline ?? '')
  const exact = version
    ? timelines.find((row) => Number(row.ep) === ep && String(row.version) === version)
    : null
  return exact ?? timelines.find((row) => Number(row.ep) === ep) ?? null
}

export function timelineQcBlockReason(timeline?: Row | null): string | null {
  if (!timeline) return '未选择时间线版本，不能提交质检'
  if (Number(timeline.stale ?? 0) > 0) {
    return `时间线 ${timeline.version} 还有 ${timeline.stale} 个过期片段，需先重建片段索引`
  }
  if (String(timeline.status ?? '').includes('草稿')) {
    return `时间线 ${timeline.version} 仍是草稿，需输出正式版本后再质检`
  }
  return null
}

/**
 * 是否已经有成片输出。
 *
 * 分集页拿到的是派生出来的成片编号（`outputId`）；内容状态里的 draft / 草稿与
 * 「已输出」不是同一套枚举，只比状态会把已出片的集再交一次输出。没有成片编号时
 * 退回旧的状态判断，供还没接派生口径的页面使用。
 */
export function episodeOutputDone(episode: Row): boolean {
  const outputId = String(episode.outputId ?? '').trim()
  if (outputId) return true
  return String(episode.status ?? '') === '已输出'
}

/** 输出单集前先解释阻断原因；已输出、质检未过、时间线过期或预算用尽都不能继续。 */
export function episodeOutputBlockReason(episode: Row, timeline: Row | null, project?: Row): string | null {
  const no = Number(episode.no ?? 0)
  if (episodeOutputDone(episode)) return `第 ${no} 集已经输出，如需新版本请在时间线重新合成`
  if (String(episode.qc ?? '') !== 'PASS') {
    return `第 ${no} 集质检状态为「${qualityResultLabel(episode.qc || '未开始')}」，需通过质检后才能输出`
  }
  if (!timeline) return `第 ${no} 集缺少时间线版本，需先完成合成`
  if (Number(timeline.stale ?? 0) > 0) {
    return `第 ${no} 集时间线还有 ${timeline.stale} 个过期片段，需重建索引后才能输出`
  }
  if (String(timeline.status ?? '').includes('草稿') || String(timeline.status ?? '') === '编辑中') {
    return `第 ${no} 集时间线仍为「${timeline.status}」，需输出正式版本后才能生成成片`
  }
  if (budgetUsedUp(project)) {
    return `预算已用 100%（${budgetText(project)}），不能输出新成片；请追加预算或缩减范围`
  }
  return null
}

/** 批量输出只处理未输出分集；任一待输出分集不满足条件即整体阻断，避免部分成功难以解释。 */
export function batchOutputBlockReason(episodes: Row[], timelines: Row[], project?: Row): string | null {
  const pending = episodes
    .filter((row) => !episodeOutputDone(row))
    .sort((a, b) => Number(a.no ?? 0) - Number(b.no ?? 0))
  if (!pending.length) return '当前项目没有待输出的分集'
  for (const episode of pending) {
    const blocked = episodeOutputBlockReason(episode, findEpisodeTimeline(episode, timelines), project)
    if (blocked) return blocked
  }
  return null
}

export function checklistReady(checklist: Row[]): boolean {
  return checklist.every((item) => item.status === '已就绪' || !item.required)
}

/**
 * 终审「通过」本身就是交付清单里的一项，不能反过来当终审的前置条件。
 *
 * 交付清单里的「终审通过」要等审核完成后才会变成已就绪；如果终审入口拿整张
 * 清单卡通过，页面就永远点不动（接口层却能过）。这里只把终审之前就该具备的
 * 必需项当作前置。
 */
export function reviewChecklistMissing(checklist: Row[]): Row[] {
  return checklist.filter(
    (item) => Boolean(item.required) && String(item.item ?? '') !== '终审通过' && item.status !== '已就绪',
  )
}

export function reviewChecklistReady(checklist: Row[]): boolean {
  return reviewChecklistMissing(checklist).length === 0
}

/**
 * 质检结论只看后端口径：报告结果是 `PASS / REVIEW_REQUIRED / FAIL`，
 * 项目卡片上也可能显示中文「通过 / 良好」。先排否定词，再认通过口径，
 * 避免把「未通过」当成「通过」。
 */
export function qualityPass(project?: Row): boolean {
  const quality = String(project?.quality ?? '')
  if (/FAIL|REVIEW_REQUIRED|未通过|不通过|退回/.test(quality)) return false
  return /PASS|通过|良好/.test(quality)
}

/** 交付清单里的质检项由后端按最新报告算出，项目卡片上没有质检字段时以它为准。 */
function checklistQualityOk(checklist: Row[]): boolean {
  const item = checklist.find((row) => String(row.item ?? '').includes('质检报告'))
  return item ? String(item.status ?? '') === '已就绪' : false
}

/** 终审前的质检口径：项目卡片结论或清单质检项任一通过即可。 */
export function reviewQualityReady(project: Row | undefined, checklist: Row[]): boolean {
  return qualityPass(project) || checklistQualityOk(checklist)
}

/** 终审退回只要求项目仍在待审节点；终审通过还要求集数、质检与交付清单同时满足。 */
export function reviewBlockReason(project: Row | undefined, result: '通过' | '退回', checklist: Row[]): string | null {
  const status = String(project?.status ?? '')
  if (status !== '待最终审核') {
    return `项目当前为「${status || '未知'}」，只有「待最终审核」可以提交终审`
  }
  if (result === '退回') return null
  const done = Number(project?.done ?? 0)
  const episodes = Number(project?.episodes ?? 0)
  if (done < episodes) return `集数未完整（${done}/${episodes}），不能终审通过`
  if (!reviewQualityReady(project, checklist)) {
    return `质检结论为「${project?.quality || '未检测'}」，有阻断项时不能终审通过`
  }
  const missing = reviewChecklistMissing(checklist)
  if (missing.length) return `${missing.length} 项必需交付物未就绪（${missing[0].item}），不能终审通过`
  return null
}

/** 交付前一致性差异：逐集点名成片、时间线与终审快照哪里对不上，不压成一句「存在差异」。 */
export function consistencyBlockReason(rows: Row[] = []): string | null {
  const broken = rows.filter((row) => row.ok === false)
  if (!broken.length) return null
  const first = broken[0]
  const texts = Array.isArray(first.diffs)
    ? (first.diffs as Row[]).map((diff) => String(diff.text ?? '')).filter(Boolean)
    : []
  const head = `第 ${first.episode ?? '?'} 集：${texts[0] || '成片与时间线或终审快照不一致'}`
  return broken.length > 1 ? `${head}，另有 ${broken.length - 1} 集同类差异` : head
}

/** 已过终审环节的状态：交付与归档都在终审之后，不能因为状态变了就说终审没通过。 */
const FINAL_REVIEWED_STATUSES = ['已完成', '已交付', '已归档']

export function finalReviewed(project: Row | undefined): boolean {
  return FINAL_REVIEWED_STATUSES.includes(String(project?.status ?? ''))
}

export function deliveryBlockReason(
  project: Row | undefined,
  checklist: Row[],
  consistency: Row[] = [],
): string | null {
  const status = String(project?.status ?? '')
  if (status !== '已完成') {
    return `项目当前为「${status || '未知'}」，需终审通过并进入「已完成」后才能交付`
  }
  const inconsistent = consistencyBlockReason(consistency)
  if (inconsistent) return `${inconsistent}，不能生成交付包`
  const missing = checklist.filter((item) => item.required && item.status !== '已就绪')
  if (missing.length) return `${missing.length} 项必需交付物未就绪（${missing[0].item}），不能生成交付包`
  return null
}
