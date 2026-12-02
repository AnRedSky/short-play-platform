/**
 * 工作流口径：阶段链与动作过滤。
 *
 * 状态机与阶段链的唯一来源是服务端：前端不再保留一份本地状态迁移表，
 * 只负责把服务端下发的阶段链与可执行动作渲染出来。
 */
import type { Row, StageRow, GateAction, StageTone } from '../services/types'

export type { GateAction, StageRow, StageTone }

/** 七段阶段顺序：与后端状态机同序（剧本创作→导演规划→视频生产→音频字幕→后期合成→质量检测→终审交付）。 */
export const PROJECT_STAGE_ORDER = ['script', 'plan', 'video', 'audio', 'post', 'qc', 'delivery'] as const

/**
 * 七段阶段链的展示状态。
 *
 * 顺序与「当前段」一律以服务端为准：后端已经给出 state 时原样使用，不再本地排一遍；
 * 只有旧接口没有 state 时才按项目下发的 stageIndex 兜底，避免两端各排一次导致错位。
 */
export function buildStageChain(project: Row, pipeline: Row[]): StageRow[] {
  const stages = pipeline.filter((stage) => stage.key !== 'brief')
  const fromServer = stages.some((stage) => stage.state)
  const currentIndex = fromServer
    ? stages.findIndex((stage) => stage.state === 'now' || stage.state === 'blocked')
    : Math.max(0, Number(project.stageIndex ?? 0))
  const blocked = project.status === '异常中' || project.status === '已暂停'
  return stages.map((stage, index) => {
    const state: StageRow['state'] = fromServer
      ? (String(stage.state) as StageRow['state'])
      : index < currentIndex
        ? 'done'
        : index === currentIndex
          ? blocked
            ? 'blocked'
            : 'now'
          : 'todo'
    return {
      key: String(stage.key),
      name: String(stage.name ?? ''),
      owner: String(stage.owner ?? ''),
      gate: String(stage.gate ?? ''),
      out: String(stage.out ?? ''),
      state,
    }
  })
}

/** 当前身份可执行的项目治理动作：由服务端下发的动作清单再按权限过滤一次。 */
export function allowedActions(project: Row, permissions: string[]): GateAction[] {
  const actions = (project.allowedActions ?? []) as GateAction[]
  return actions.filter((action) => permissions.includes(action.permission))
}

export function progressOf(project: Row, pipeline: Row[]): number {
  if (project.status === '已归档' || project.status === '已交付') return 100
  const chain = buildStageChain(project, pipeline)
  const index = chain.findIndex((stage) => stage.state === 'now' || stage.state === 'blocked')
  if (index < 0) return project.status === '已终止' ? 0 : 100
  const episodeFactor = Math.max(
    0,
    Math.min(0.95, (project.done ?? 0) / Math.max(1, project.episodes ?? 1)),
  )
  return Math.round(((index + episodeFactor) / chain.length) * 100)
}
