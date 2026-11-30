/**
 * 演示层的工作流适配：把纯函数口径接到本地内存库。
 *
 * 阶段链、状态迁移与权限过滤的真实实现在 `src/domain/workflow.ts`；
 * 这里只负责从演示库取行，生产构建不会打包本文件。
 */
import { store, type Row } from './db'
import {
  GATE_ACTIONS,
  PROJECT_GOVERNANCE_ACTIONS,
  allowedActions,
  buildStageChain,
  progressOf as computeProgress,
} from '../domain/workflow'
import type { GateAction, StageRow } from '../services/types'

export { GATE_ACTIONS, PROJECT_GOVERNANCE_ACTIONS, allowedActions }
export type { GateAction, StageRow }

export function stageChain(project: Row): StageRow[] {
  return buildStageChain(project, store.table('stagePipeline'))
}

export function permissionsOf(identityId: string): string[] {
  const identity = store.table('identities').find((row) => row.id === identityId)
  if (!identity) return []
  const role = store.table('roles').find((row) => row.code === identity.role)
  return (role?.perms ?? []) as string[]
}

export function identityOf(identityId: string): Row | undefined {
  return store.table('identities').find((row) => row.id === identityId)
}

export function progressOf(project: Row): number {
  return computeProgress(project, store.table('stagePipeline'))
}
