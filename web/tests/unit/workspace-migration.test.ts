/**
 * S3·SCR-15：本地历史正文上行的迁移工具。
 *
 * 迁移要可核对、可重试、可回看：一致的跳过、空白的写入、已有不同内容的留给人决定，
 * 搬完逐段比对；重跑不产生重复版本。
 */
import { describe, expect, it } from 'vitest'

import {
  buildBundle,
  compareWithRemote,
  fingerprintOfBlocks,
  retryTargets,
  runMigration,
  type MigrationDeps,
} from '../../src/views/workspace/create/domain/workspace-migration'
import type { Row } from '../../src/services/types'

function docOf(texts: string[]) {
  return JSON.stringify({
    scenes: [
      {
        id: 's-1',
        no: '01',
        location: '旧书店',
        space: '内景',
        time: '夜',
        chars: ['林夏'],
        goal: '夜访',
        blocks: texts.map((text, index) => ({
          id: `b-${index}`,
          type: index === 0 ? 'action' : 'dialogue',
          speaker: index === 0 ? '' : '林夏',
          tone: '',
          text,
        })),
      },
    ],
    structureConfirmed: '',
  })
}

const CONTENT = {
  'script.1': { doc: docOf(['雨夜，林夏冲进旧书店。', '还有别的版本吗？']) },
  'script.2': { doc: docOf(['邮局门口，风很大。']) },
  'script.3': { doc: '   ' },
}

const EPISODE_IDS = { 1: 'ep-1', 2: 'ep-2', 3: 'ep-3' }

describe('迁移包', () => {
  it('按集抽取正文并生成指纹，空正文与未落库的集不入包', () => {
    const bundle = buildBundle({
      projectId: 'p-1',
      content: CONTENT,
      episodeIds: EPISODE_IDS,
      now: '2026-12-02T00:00:00.000Z',
    })
    expect(bundle.episodes.map((row) => row.ep)).toEqual([1, 2])
    expect(bundle.episodes[0].fingerprint).toBe(
      fingerprintOfBlocks([
        { block_type: '动作', speaker: '', content: '雨夜，林夏冲进旧书店。' },
        { block_type: '对白', speaker: '林夏', content: '还有别的版本吗？' },
      ]),
    )
    expect(bundle.format).toBe(1)
  })

  it('指纹忽略空白差异、区分说话人', () => {
    const a = fingerprintOfBlocks([{ block_type: '对白', speaker: '林夏', content: '在吗？' }])
    const b = fingerprintOfBlocks([{ block_type: '对白', speaker: '林夏', content: ' 在吗？ ' }])
    const c = fingerprintOfBlocks([{ block_type: '对白', speaker: '店主', content: '在吗？' }])
    expect(a).toBe(b)
    expect(a).not.toBe(c)
  })
})

describe('逐段比对', () => {
  it('一致的正文没有差异', () => {
    const diffs = compareWithRemote(1, docOf(['雨夜。', '还有吗？']), {
      scenes: [
        {
          scene_number: 1,
          blocks: [
            { block_type: '动作', speaker: '', content: '雨夜。' },
            { block_type: '对白', speaker: '林夏', content: '还有吗？' },
          ],
        },
      ],
    })
    expect(diffs).toEqual([])
  })

  it('少段、改字都能指出第几段以及期望与实际', () => {
    const diffs = compareWithRemote(2, docOf(['雨夜。', '还有吗？']), {
      scenes: [
        { scene_number: 1, blocks: [{ block_type: '动作', speaker: '', content: '雨夜。' }] },
      ],
    })
    expect(diffs).toHaveLength(1)
    expect(diffs[0]).toMatchObject({ ep: 2, blockNumber: 2, expected: expect.stringContaining('还有吗？'), actual: '（无）' })
  })
})

describe('执行迁移', () => {
  const bundle = buildBundle({
    projectId: 'p-1',
    content: CONTENT,
    episodeIds: EPISODE_IDS,
    now: '2026-12-02T00:00:00.000Z',
  })

  /** 一个按集落库的假服务端：写入后按场次号归组，读回就是服务端视角。 */
  function fakeServer(options: { preset?: Record<string, Row>; truncate?: boolean } = {}) {
    const store: Record<string, Row> = { ...(options.preset ?? {}) }
    const saves: string[] = []
    const deps: MigrationDeps = {
      readEpisodeScript: async (id) => store[id] ?? { version_number: null, scenes: [], unbound_blocks: [] },
      saveEpisodeScript: async (id, payload) => {
        saves.push(id)
        const version = Number(store[id]?.version_number ?? 0) + 1
        const blocks = (payload.blocks as Row[]).map((row) =>
          options.truncate ? { ...row, content: '被截断的正文。' } : row,
        )
        const scenes = (payload.scenes as Row[]).map((scene) => ({
          ...scene,
          blocks: blocks.filter((row) => row.scene_number === scene.scene_number),
        }))
        store[id] = {
          version_number: version,
          scenes,
          unbound_blocks: blocks.filter((row) => !row.scene_number),
        }
        return { version: { version_number: version } }
      },
    }
    return { deps, store, saves }
  }

  it('云端空白时写入并逐段比对一致', async () => {
    const server = fakeServer()
    const report = await runMigration(server.deps, bundle)
    expect(report.total).toBe(2)
    expect(report.migrated).toBe(2)
    expect(report.failed).toBe(0)
    expect(report.summary).toContain('迁移 2')
    expect(server.store['ep-1'].version_number).toBe(1)
  })

  it('云端已是同一份正文时跳过，不重复建版本', async () => {
    const server = fakeServer({
      preset: {
        'ep-1': {
          version_number: 2,
          scenes: [
            {
              scene_number: 1,
              blocks: [
                { block_type: '动作', speaker: '', content: '雨夜，林夏冲进旧书店。' },
                { block_type: '对白', speaker: '林夏', content: '还有别的版本吗？' },
              ],
            },
          ],
          unbound_blocks: [],
        },
      },
    })
    const report = await runMigration(server.deps, bundle)
    expect(report.skipped).toBe(1)
    expect(report.migrated).toBe(1)
    expect(server.saves).toEqual(['ep-2'])
    expect(server.store['ep-1'].version_number).toBe(2)
  })

  it('云端已有不同内容时保留云端并给出差异', async () => {
    const server = fakeServer({
      preset: {
        'ep-1': {
          version_number: 4,
          scenes: [{ scene_number: 1, blocks: [{ block_type: '动作', speaker: '', content: '别人的版本。' }] }],
          unbound_blocks: [],
        },
      },
    })
    const report = await runMigration(server.deps, bundle)
    const conflict = report.results.find((row) => row.ep === 1)
    expect(conflict?.outcome).toBe('conflict')
    expect(conflict?.diffs.length).toBeGreaterThan(0)
    expect(conflict?.message).toContain('第 4 版')
    expect(server.store['ep-1'].version_number).toBe(4)
  })

  it('确认覆盖时按本地正文写入新版本，云端旧版仍在历史里', async () => {
    const server = fakeServer({
      preset: {
        'ep-1': {
          version_number: 4,
          scenes: [{ scene_number: 1, blocks: [{ block_type: '动作', speaker: '', content: '别人的版本。' }] }],
          unbound_blocks: [],
        },
      },
    })
    const report = await runMigration(server.deps, bundle, { force: [1] })
    const forced = report.results.find((row) => row.ep === 1)
    expect(forced?.outcome).toBe('migrated')
    expect(forced?.versionNumber).toBe(5)
    expect(forced?.diffs).toEqual([])
  })

  it('单集失败不影响其它集，重试只补失败的集', async () => {
    const server = fakeServer()
    const inner = server.deps.saveEpisodeScript
    let attempts = 0
    const flaky: MigrationDeps = {
      ...server.deps,
      saveEpisodeScript: async (id, payload) => {
        attempts += 1
        if (attempts === 1) throw new Error('网络中断')
        return inner(id, payload)
      },
    }
    const first = await runMigration(flaky, bundle)
    expect(first.failed).toBe(1)
    expect(first.migrated).toBe(1)
    expect(retryTargets(first)).toEqual([1])

    const second = await runMigration(flaky, bundle, { onlyFailed: retryTargets(first) })
    expect(second.total).toBe(1)
    expect(second.results[0].ep).toBe(1)
    expect(second.migrated).toBe(1)
    expect(retryTargets(second)).toEqual([])
  })

  it('写入成功但比对不一致时判为失败并给差异', async () => {
    const server = fakeServer({ truncate: true })
    const report = await runMigration(server.deps, bundle)
    expect(report.results.every((row) => row.outcome === 'failed')).toBe(true)
    expect(report.results[0].diffs.length).toBeGreaterThan(0)
  })
})
