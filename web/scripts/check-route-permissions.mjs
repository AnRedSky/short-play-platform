#!/usr/bin/env node
/**
 * 门禁：前端路由权限与后端权限目录必须一一对得上（BAS-10）。
 *
 * 后端是权限的唯一来源：`docs/04-接口与契约/contracts/permission-matrix.json` 由
 * `python scripts/check_permission_matrix.py --update` 从路由代码生成。
 * 这里只做两件事：
 *   1. 前端路由声明的每个权限码，后端目录里必须存在；
 *   2. 后端目录里的每个权限码，要么有前端入口，要么在 EXEMPT 里写明为什么不需要。
 *
 * 任何一边多出或缺失都会失败，避免出现"界面按 A 判断、后端按 B 裁决"的错配。
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const webRoot = path.resolve(here, '..')
const repoRoot = path.resolve(webRoot, '..')

const routes = JSON.parse(fs.readFileSync(path.join(webRoot, 'src/config/routes.json'), 'utf8'))
const matrixPath = path.join(repoRoot, 'docs/04-接口与契约/contracts/permission-matrix.json')

if (!fs.existsSync(matrixPath)) {
  console.error(
    '[route-permissions] 缺少后端权限矩阵：先在仓库根目录执行 python scripts/check_permission_matrix.py --update',
  )
  process.exit(1)
}

const matrix = JSON.parse(fs.readFileSync(matrixPath, 'utf8'))
const backendCodes = new Set(matrix.permissions.map((row) => row.code))

/** 没有前端独立入口的权限：接口级或并入其他页面，逐条写明原因。 */
const EXEMPT = new Map([
  ['asset.manage', '素材登记与质检为素材库页内按钮级权限'],
  ['audit.export', '审计导出无独立页面，入口在审计日志页内'],
  ['audit.read', '审计日志页按 compliance.read 进入，导出与检索按 audit 权限判定'],
  ['compliance.write', '合规规则维护为风险页内按钮级权限'],
  ['cost.export', '成本导出无独立页面，入口在成本台账页内'],
  ['cost.manage', '预算与阈值维护为预算页内按钮级权限'],
  ['enterprise.edit', '企业信息编辑在 orgs/enterprise 页内按 org.manage 判定'],
  ['notify.handle', '通知处理为全局浮层，不占路由'],
  ['org.manage', '组织与成员维护为列表页内按钮级权限'],
  ['project.create', '立项在项目列表页内以按钮级权限判定，不是独立路由'],
  ['script.review', '剧本审核在 creation/review 页内按按钮级权限判定'],
  ['task.operate', '任务操作在任务列表页内按按钮级权限判定'],
])

const frontendCodes = new Map()
for (const route of routes) {
  const permissions = Array.isArray(route.permission) ? route.permission : [route.permission]
  for (const code of permissions.filter(Boolean)) {
    if (!frontendCodes.has(code)) frontendCodes.set(code, [])
    frontendCodes.get(code).push(route.path)
  }
}

const missingInBackend = [...frontendCodes.keys()].filter((code) => !backendCodes.has(code))
const missingInFrontend = [...backendCodes].filter(
  (code) => !frontendCodes.has(code) && !EXEMPT.has(code),
)
const staleExempt = [...EXEMPT.keys()].filter(
  (code) => frontendCodes.has(code) || !backendCodes.has(code),
)

console.log(
  `[route-permissions] 路由 ${routes.length} 条，前端权限 ${frontendCodes.size} 个，后端权限 ${backendCodes.size} 个`,
)

if (missingInBackend.length || missingInFrontend.length || staleExempt.length) {
  console.error('[route-permissions] 失败：')
  for (const code of missingInBackend) {
    console.error(`  - 前端要求但后端不存在：${code}（${frontendCodes.get(code).join(', ')}）`)
  }
  for (const code of missingInFrontend) {
    console.error(`  - 后端存在但前端无入口且未登记豁免：${code}`)
  }
  for (const code of staleExempt) {
    console.error(`  - 豁免已过期：${code}（前端已使用或后端已删除）`)
  }
  process.exit(1)
}

console.log('[route-permissions] 通过：前后端权限口径一致，无缺失或多余项')
