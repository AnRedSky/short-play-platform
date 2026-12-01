/**
 * S3·SCR-14：工作台正文与按集接口的对账层。
 *
 * 工作台的正文是「场次 + 六类段落」，服务端按「场次骨架 + 五类段落」落库，差异只在本层收敛：
 * 写入时把场次、段落摊平成一次按集保存；读回时按场次号复原编辑器结构。转换不求一一对应
 * 展示态字段（人物清单由对白说话人推回、内外景由时间行推回），但正文一字不丢。
 */
import type { Row } from '../../../../services/types.ts'
import { parseScriptDoc, type ScriptBlock, type ScriptBlockType, type ScriptDoc, type ScriptScene } from './episode-script'
import { toApiBlockType, fromApiBlockType, type ApiBlockType } from './script-sync'

export interface EpisodeDocDeps {
  readEpisodeScript: (episodeId: string) => Promise<Row>
  saveEpisodeScript: (episodeId: string, payload: Row) => Promise<Row>
}

export interface EpisodeDocPayload {
  scenes: Array<{ scene_number: number; location: string; time_of_day: string; summary: string }>
  blocks: Array<{ block_type: ApiBlockType; speaker: string; content: string; scene_number?: number }>
}

export interface EpisodeDocLoad {
  ok: boolean
  doc: string
  versionNumber: number | null
  message: string
}

export interface EpisodeDocSave {
  ok: boolean
  versionNumber: number | null
  message: string
}

function sceneNumberOf(scene: ScriptScene, index: number): number {
  const numeric = Number(String(scene.no ?? '').replace(/\D/g, ''))
  return Number.isFinite(numeric) && numeric > 0 ? numeric : index + 1
}

/** 本地正文 → 按集保存载荷：场次按集内序号编号，段落一律按场次号归场。 */
export function payloadFromDoc(doc: string): EpisodeDocPayload {
  const parsed = parseScriptDoc(doc)
  const scenes: EpisodeDocPayload['scenes'] = []
  const blocks: EpisodeDocPayload['blocks'] = []
  parsed.scenes.forEach((scene, index) => {
    const number = sceneNumberOf(scene, index)
    scenes.push({
      scene_number: number,
      location: String(scene.location ?? '').slice(0, 200),
      time_of_day: String(scene.time ?? '').slice(0, 60),
      summary: String(scene.goal ?? '').slice(0, 2000),
    })
    for (const block of scene.blocks) {
      const content = String(block.text ?? '').trim()
      if (!content) continue
      blocks.push({
        block_type: toApiBlockType(block.type),
        speaker: String(block.speaker ?? '').trim().slice(0, 120),
        content: content.slice(0, 5000),
        scene_number: number,
      })
    }
  })
  return { scenes, blocks }
}

function blockFromRow(row: Row): ScriptBlock | null {
  const content = String(row.content ?? '').trim()
  if (!content) return null
  return {
    id: String(row.id ?? `b-${Math.random().toString(36).slice(2, 9)}`),
    type: fromApiBlockType(String(row.block_type ?? '')) as ScriptBlockType,
    speaker: String(row.speaker ?? ''),
    tone: '',
    text: content,
  }
}

function sceneFromRow(row: Row, fallbackNumber: number): ScriptScene {
  const rows = Array.isArray(row.blocks) ? (row.blocks as Row[]) : []
  const blocks = rows.map(blockFromRow).filter((block): block is ScriptBlock => block !== null)
  const chars = [...new Set(blocks.map((block) => block.speaker).filter(Boolean))]
  const time = String(row.time_of_day ?? '')
  return {
    id: `s-${fallbackNumber}-${Math.random().toString(36).slice(2, 7)}`,
    no: String(row.scene_number ?? fallbackNumber).padStart(2, '0'),
    location: String(row.location ?? ''),
    space: time.includes('外') ? '外景' : '内景',
    time: time || '日',
    chars,
    goal: String(row.summary ?? ''),
    blocks,
  }
}

/** 服务端按集正文 → 编辑器正文；没有任何段落时返回空，页面继续用自己的骨架。 */
export function docFromEpisodeScript(data: Row): string {
  const scenes = Array.isArray(data.scenes) ? (data.scenes as Row[]) : []
  const unbound = Array.isArray(data.unbound_blocks) ? (data.unbound_blocks as Row[]) : []
  const built: ScriptScene[] = scenes.map((row, index) =>
    sceneFromRow(row, Number(row.scene_number ?? index + 1)),
  )
  if (unbound.length) {
    const loose = unbound.map(blockFromRow).filter((block): block is ScriptBlock => block !== null)
    if (loose.length) {
      built.push({
        id: `s-loose-${Math.random().toString(36).slice(2, 7)}`,
        no: '99',
        location: '未归场',
        space: '内景',
        time: '日',
        chars: [...new Set(loose.map((block) => block.speaker).filter(Boolean))],
        goal: '未归入场次的段落',
        blocks: loose,
      })
    }
  }
  if (!built.length) return ''
  return JSON.stringify({ scenes: built, structureConfirmed: '' })
}

/** 读按集正文：远端有内容才落回工作台，远端为空时保持本地骨架不动。 */
export async function loadEpisodeDoc(
  deps: EpisodeDocDeps,
  episodeId: string,
): Promise<EpisodeDocLoad> {
  try {
    const data = await deps.readEpisodeScript(episodeId)
    const doc = docFromEpisodeScript(data)
    const versionNumber = Number(data.version_number ?? 0) || null
    return {
      ok: true,
      doc,
      versionNumber,
      message: doc ? '' : '云端还没有这一集正文',
    }
  } catch (error) {
    return {
      ok: false,
      doc: '',
      versionNumber: null,
      message: error instanceof Error ? error.message : '正文读取失败',
    }
  }
}

/** 写按集正文：载荷为空就跳过，避免把空正文推上去顶掉云端内容。 */
export async function saveEpisodeDoc(
  deps: EpisodeDocDeps,
  episodeId: string,
  doc: string,
): Promise<EpisodeDocSave> {
  const payload = payloadFromDoc(doc)
  if (!payload.blocks.length) {
    return { ok: false, versionNumber: null, message: '正文还是空的，先写一段再同步' }
  }
  try {
    const data = await deps.saveEpisodeScript(episodeId, {
      scenes: payload.scenes,
      blocks: payload.blocks,
    })
    const versionNumber = Number((data.version as Row | undefined)?.version_number ?? 0) || null
    return { ok: true, versionNumber, message: '已同步到云端' }
  } catch (error) {
    const raw = (error ?? {}) as Row
    if (String(raw.code ?? '') === 'SCRIPT_BLOCK_CONFLICT') {
      return { ok: false, versionNumber: null, message: '云端正文已被改动，本次改动留在本地，请刷新后合并' }
    }
    const message = error instanceof Error ? error.message : '正文同步失败'
    return { ok: false, versionNumber: null, message: `云端同步失败：${message}` }
  }
}
