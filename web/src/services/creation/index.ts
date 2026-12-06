import { http } from '../../api/client'
import type { Row } from '../types.ts'
import { projectRef } from '../projects/registry'
import { toCharacterBody, toCharacterRow } from './contract'

/**
 * 创意与剧本域：创意简报、剧本、审核与人物档案。
 *
 * 只保留页面实际在跑的入口；剧本列表、版本差异、小说改编等能力后端尚未提供，
 * 等接口落地时随功能一并加回，避免继续维护一批无人调用的假契约。
 */
export const creationApi = {
  createBrief: (payload: Record<string, unknown>) => http.post<Row>('/briefs', payload),
  generateCreativePlans: (payload: Record<string, unknown>) => http.post<Row[]>('/creative-plans/generate', payload),
  selectCreativePlan: (id: string, project: string) => http.post<Row>(`/creative-plans/${id}/select`, { project }),
  createBlankScript: (payload: Record<string, unknown>) => http.post<Row>('/scripts/blank', payload),
  reviewScript: (scriptId: string, payload: Record<string, unknown>) => http.post(`/scripts/${scriptId}/review`, payload),
  /** 审核前的待处理项清单：未绑定人物、空场次、超时长，逐项带定位。 */
  listScriptPendingItems: (versionId: string) =>
    http.get<Row>(`/script-versions/${encodeURIComponent(versionId)}/pending-items`),
  /** 按集读整篇正文：场次骨架与段落一起给出。 */
  readEpisodeScript: (episodeId: string) =>
    http.get<Row>(`/episodes/${encodeURIComponent(episodeId)}/script-blocks`),
  /** 按集整篇保存：场次随段落克隆进新版本。 */
  saveEpisodeScript: (episodeId: string, payload: Record<string, unknown>) =>
    http.post<Row>(`/episodes/${encodeURIComponent(episodeId)}/script-blocks`, payload),
  /** 一版正文的段落序列：工作台读写正文的唯一数据源。 */
  listScriptBlocks: (versionId: string) =>
    http.get<Row[]>(`/script-versions/${encodeURIComponent(versionId)}/blocks`),
  /** 整版保存：一律生成新版本，回执带合并结果与新的段落编号。 */
  saveScriptBlocks: (versionId: string, payload: Record<string, unknown>) =>
    http.post<Row>(`/script-versions/${encodeURIComponent(versionId)}/blocks`, payload),
  /** 人物档案挂在项目下：创建后由后端回传档案字段，页面不用自己补。 */
  createCharacter: async (payload: Record<string, unknown>) => {
    const created = await http.post<Row>(
      `/projects/${projectRef(String(payload.project ?? ''))}/characters`,
      toCharacterBody(payload),
    )
    return toCharacterRow(created)
  },
  /** 道具与服装共用一张台账：分类由页面选，后端只存名称、分类、归属与描述。 */
  createProp: (projectId: string, payload: Record<string, unknown>) =>
    http.post<Row>(`/projects/${projectRef(projectId)}/props`, {
      name: String(payload.name ?? '').trim(),
      description: String(payload.description ?? '').trim(),
      kind: String(payload.kind ?? '道具'),
      owner: String(payload.owner ?? '').trim(),
      state: String(payload.state ?? '').trim(),
    }),
  /** 编辑已建好的道具档案：整份提交，改分类、归属与描述都走这一处。 */
  updateProp: (id: string, payload: Record<string, unknown>) =>
    http.patch<Row>(`/props/${encodeURIComponent(id)}`, {
      name: String(payload.name ?? '').trim(),
      description: String(payload.description ?? '').trim(),
      kind: String(payload.kind ?? '道具'),
      owner: String(payload.owner ?? '').trim(),
      state: String(payload.state ?? '').trim(),
    }),
  /** 场景档案：与正文地点同名，定稿页的场景描述、状态变化才取得到这一段。 */
  createScene: (projectId: string, payload: Record<string, unknown>) =>
    http.post<Row>(`/projects/${projectRef(projectId)}/scenes`, {
      name: String(payload.name ?? '').trim(),
      description: String(payload.description ?? '').trim(),
      scene_type: String(payload.scene_type ?? '内景'),
      layout: String(payload.layout ?? '').trim(),
      lighting: String(payload.lighting ?? '').trim(),
      color_tone: String(payload.color_tone ?? '').trim(),
      props_note: String(payload.props_note ?? '').trim(),
    }),
  /** 编辑已建好的场景档案：漏写的光线、色调、陈设都从这里补。 */
  updateScene: (id: string, payload: Record<string, unknown>) =>
    http.patch<Row>(`/scenes/${encodeURIComponent(id)}`, {
      name: String(payload.name ?? '').trim(),
      description: String(payload.description ?? '').trim(),
      scene_type: String(payload.scene_type ?? '内景'),
      layout: String(payload.layout ?? '').trim(),
      lighting: String(payload.lighting ?? '').trim(),
      color_tone: String(payload.color_tone ?? '').trim(),
      props_note: String(payload.props_note ?? '').trim(),
    }),
  deleteCharacter: (id: string) => http.del(`/characters/${encodeURIComponent(id)}`),
  /** 人物外观版本：后端只存外观要点与提示词，版本号由后端递增。 */
  addCharacterVersion: (id: string, payload: { appearance: string; prompt: string }) =>
    http.post(`/characters/${encodeURIComponent(id)}/versions`, payload),
  /** 全项目角色基线概览：谁定了基线、覆盖几集、哪几集偏离。 */
  visualBaselines: (project: string) =>
    http.get<Row>(`/projects/${projectRef(project)}/visual-baselines`),
  /** 定角色基线：可钉素材，也可只钉角色版本。 */
  createVisualBaseline: (
    project: string,
    characterId: string,
    payload: { asset_id?: string | null; character_version_id?: string | null; note?: string },
  ) =>
    http.post<Row>(
      `/projects/${projectRef(project)}/characters/${encodeURIComponent(characterId)}/visual-baseline`,
      payload,
    ),
  /** 把当前基线挂到集：不给集号即覆盖全剧，回执带逐集校验结论。 */
  applyVisualBaseline: (project: string, characterId: string, episodes: number[] = []) =>
    http.post<Row>(
      `/projects/${projectRef(project)}/characters/${encodeURIComponent(characterId)}/visual-baseline/apply`,
      { episodes },
    ),
}
