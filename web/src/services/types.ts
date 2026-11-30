/**
 * 取数层共用类型。
 *
 * 页面与 service 只认「后端口径的一行数据」，不依赖任何本地数据源实现；
 * 这里从演示数据层抽出，避免页面为了一个行类型反向依赖演示层。
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- 后端回执在契约层未逐字段建模
export type Row = Record<string, any>

export type StageTone = 'primary' | 'default' | 'ghost'

/** 项目治理动作：动作键、文案、所需权限与迁移目标。 */
export interface GateAction {
  key: string
  label: string
  tone?: StageTone
  permission: string
  next: string
  needReason?: boolean
  hint?: string
}

/** 阶段链一行：七段制作链路里的一个阶段。 */
export interface StageRow {
  key: string
  name: string
  owner: string
  gate: string
  out: string
  state: 'overview' | 'done' | 'now' | 'blocked' | 'todo'
}
