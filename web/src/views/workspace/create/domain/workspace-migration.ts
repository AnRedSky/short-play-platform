/**
 * S3·SCR-15：本地历史工作区上行的迁移工具。
 *
 * 老项目的正文只活在浏览器本地，换成云端权威之后必须能一次性搬上去，且搬得可核对：
 * 先按「每集正文指纹」判断云端现状，一致的跳过、空白的写入、已有不同内容的留给人决定，
 * 搬完再逐段比对。任何一集失败都不影响其它集，重跑时只补未成功的集，不会重复建版本。
 */
import { payloadFromDoc, type EpisodeDocPayload } from './episode-script-bridge'
import type { Row } from '../../../../services/types.ts'

export interface MigrationEpisode {
  ep: number
  episodeId: string
  doc: string
  fingerprint: string
}

export interface MigrationBundle {
  format: 1
  projectId: string
  exportedAt: string
  episodes: MigrationEpisode[]
}

export interface EpisodeDiff {
  ep: number
  sceneNumber: number
  blockNumber: number
  expected: string
  actual: string
}

export type EpisodeOutcome = 'migrated' | 'skipped' | 'conflict' | 'failed' | 'empty'

export interface EpisodeResult {
  ep: number
  outcome: EpisodeOutcome
  versionNumber: number | null
  diffs: EpisodeDiff[]
  message: string
}

export interface MigrationReport {
  total: number
  migrated: number
  skipped: number
  conflict: number
  failed: number
  empty: number
  results: EpisodeResult[]
  summary: string
}

export interface MigrationDeps {
  readEpisodeScript: (episodeId: string) => Promise<Row>
  saveEpisodeScript: (episodeId: string, payload: Row) => Promise<Row>
}

/** 段落指纹只看「类型 + 说话人 + 正文」，跨版本比对不会被版本号与编号抖动干扰。 */
export function fingerprintOfBlocks(
  blocks: Array<{ block_type?: string; speaker?: string; content?: string }>,
): string {
  const parts = blocks.map(
    (row) =>
      `${row.block_type ?? ''}\u0001${String(row.speaker ?? '').trim()}\u0001${String(
        row.content ?? '',
      ).trim()}`,
  )
  let hash = 5381
  for (const char of parts.join('\u0002')) {
    hash = ((hash << 5) + hash + char.codePointAt(0)!) % 2147483647
  }
  return `${parts.length}-${hash.toString(16)}`
}

function blocksOfPayload(doc: string): EpisodeDocPayload['blocks'] {
  return payloadFromDoc(doc).blocks
}

function remoteBlocks(data: Row): Row[] {
  const scenes = Array.isArray(data.scenes) ? (data.scenes as Row[]) : []
  const collected: Row[] = []
  for (const scene of scenes) {
    const rows = Array.isArray(scene.blocks) ? (scene.blocks as Row[]) : []
    collected.push(...rows)
  }
  const loose = Array.isArray(data.unbound_blocks) ? (data.unbound_blocks as Row[]) : []
  collected.push(...loose)
  return collected
}

/** 逐段比对：编号按提交顺序还原，期望值来自本地正文，实际值来自云端读回。 */
export function compareWithRemote(ep: number, doc: string, data: Row): EpisodeDiff[] {
  const expected = blocksOfPayload(doc)
  const actual = remoteBlocks(data)
  const diffs: EpisodeDiff[] = []
  const total = Math.max(expected.length, actual.length)
  for (let index = 0; index < total; index += 1) {
    const left = expected[index]
    const right = actual[index]
    const expectedText = left ? `${left.block_type}｜${left.speaker ?? ''}｜${left.content}` : '（无）'
    const actualText = right
      ? `${right.block_type ?? ''}｜${right.speaker ?? ''}｜${String(right.content ?? '').trim()}`
      : '（无）'
    if (expectedText !== actualText) {
      diffs.push({
        ep,
        sceneNumber: left?.scene_number ?? 0,
        blockNumber: index + 1,
        expected: expectedText,
        actual: actualText,
      })
    }
  }
  return diffs
}

/** 组迁移包：把工作区里每集正文抽成可落盘、可复核的一条记录。 */
export function buildBundle(input: {
  projectId: string
  content: Record<string, Record<string, string>>
  episodeIds: Record<number, string>
  now?: string
}): MigrationBundle {
  const episodes: MigrationEpisode[] = []
  for (const [key, values] of Object.entries(input.content)) {
    const matched = /^script\.(\d+)$/.exec(key)
    if (!matched) continue
    const doc = String(values?.doc ?? '')
    if (!doc.trim()) continue
    const ep = Number(matched[1])
    const episodeId = String(input.episodeIds[ep] ?? '')
    if (!episodeId) continue
    episodes.push({ ep, episodeId, doc, fingerprint: fingerprintOfBlocks(blocksOfPayload(doc)) })
  }
  episodes.sort((left, right) => left.ep - right.ep)
  return {
    format: 1,
    projectId: input.projectId,
    exportedAt: input.now ?? new Date().toISOString(),
    episodes,
  }
}

async function migrateOne(
  deps: MigrationDeps,
  episode: MigrationEpisode,
  options: { force?: boolean } = {},
): Promise<EpisodeResult> {
  const payload = payloadFromDoc(episode.doc)
  if (!payload.blocks.length) {
    return { ep: episode.ep, outcome: 'empty', versionNumber: null, diffs: [], message: '本地这一集没有正文' }
  }
  const remote = await deps.readEpisodeScript(episode.episodeId)
  const rows = remoteBlocks(remote)
  const versionNumber = Number(remote.version_number ?? 0) || null
  if (rows.length && fingerprintOfBlocks(rows) === episode.fingerprint) {
    return {
      ep: episode.ep,
      outcome: 'skipped',
      versionNumber,
      diffs: [],
      message: '云端已经是这份正文，跳过',
    }
  }
  if (rows.length && !options.force) {
    return {
      ep: episode.ep,
      outcome: 'conflict',
      versionNumber,
      diffs: compareWithRemote(episode.ep, episode.doc, remote),
      message: `云端已有第 ${versionNumber ?? 1} 版正文且内容不同，保留云端，需人工确认是否覆盖`,
    }
  }
  const saved = await deps.saveEpisodeScript(episode.episodeId, {
    scenes: payload.scenes,
    blocks: payload.blocks,
  })
  const savedVersion = Number((saved.version as Row | undefined)?.version_number ?? 0) || null
  const after = await deps.readEpisodeScript(episode.episodeId)
  const diffs = compareWithRemote(episode.ep, episode.doc, after)
  if (diffs.length) {
    return {
      ep: episode.ep,
      outcome: 'failed',
      versionNumber: savedVersion,
      diffs,
      message: `已写入第 ${savedVersion ?? 1} 版，但逐段比对有 ${diffs.length} 处不一致`,
    }
  }
  return {
    ep: episode.ep,
    outcome: 'migrated',
    versionNumber: savedVersion,
    diffs: [],
    message: `已迁移为第 ${savedVersion ?? 1} 版，逐段比对一致`,
  }
}

function summarize(results: EpisodeResult[]): string {
  const count = (outcome: EpisodeOutcome) => results.filter((row) => row.outcome === outcome).length
  return [
    `共 ${results.length} 集`,
    `迁移 ${count('migrated')}`,
    `跳过 ${count('skipped')}`,
    `需确认 ${count('conflict')}`,
    `失败 ${count('failed')}`,
  ].join('，')
}

/**
 * 跑迁移：逐集处理，互不牵连。可重复执行——已迁移或与云端一致的集直接跳过，
 * 因此重试不会堆出重复版本。
 */
export async function runMigration(
  deps: MigrationDeps,
  bundle: MigrationBundle,
  options: { onlyFailed?: number[]; force?: number[] } = {},
): Promise<MigrationReport> {
  const targets = options.onlyFailed?.length
    ? bundle.episodes.filter((episode) => options.onlyFailed!.includes(episode.ep))
    : bundle.episodes
  const results: EpisodeResult[] = []
  for (const episode of targets) {
    try {
      results.push(
        await migrateOne(deps, episode, { force: Boolean(options.force?.includes(episode.ep)) }),
      )
    } catch (error) {
      results.push({
        ep: episode.ep,
        outcome: 'failed',
        versionNumber: null,
        diffs: [],
        message: error instanceof Error ? error.message : '迁移失败',
      })
    }
  }
  const count = (outcome: EpisodeOutcome) => results.filter((row) => row.outcome === outcome).length
  return {
    total: results.length,
    migrated: count('migrated'),
    skipped: count('skipped'),
    conflict: count('conflict'),
    failed: count('failed'),
    empty: count('empty'),
    results,
    summary: summarize(results),
  }
}

/** 重试入口：只把上一轮失败的集挑出来重跑，其余不再触碰。 */
export function retryTargets(report: MigrationReport): number[] {
  return report.results.filter((row) => row.outcome === 'failed').map((row) => row.ep)
}
