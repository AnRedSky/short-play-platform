#!/usr/bin/env node
/**
 * 门禁：生产构建产物不得携带演示数据。
 *
 * 演示传输层只能出现在端到端专用出包（vite build --mode e2e）里；面向部署的
 * 生产包一旦把演示数据、演示身份或"未实现接口"的兜底文案打进去，就说明某条
 * 引用链又把演示层拉回了主包。这里用产物字符串做黑名单校验，比看代码更直接。
 *
 *   node scripts/check-demo-boundary.mjs            # dist 不存在时跳过
 *   node scripts/check-demo-boundary.mjs --require  # dist 不存在视为失败（发布前用）
 */

import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'

const root = resolve(process.cwd())
const distAssets = join(root, 'dist', 'assets')
const requireBuild = process.argv.includes('--require')

/** 演示层独有标记：演示项目编号、演示持久化键、演示兜底文案、演示处理器特征串。 */
const FORBIDDEN = [
  'SP-26031',
  'sp_studio_mock_v3',
  'mock 未实现接口',
  'MockHttpError',
  'demo-endpoints',
]

function collect(dir) {
  const files = []
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry)
    if (statSync(full).isDirectory()) files.push(...collect(full))
    else if (/\.(js|css|html)$/.test(entry)) files.push(full)
  }
  return files
}

if (!existsSync(distAssets)) {
  if (requireBuild) {
    console.error('[demo-boundary] 生产构建产物缺失：先执行 npm run build 再跑门禁')
    process.exit(1)
  }
  console.log('[demo-boundary] 未发现 dist/assets，跳过（发布前请用 --require）')
  process.exit(0)
}

const files = collect(join(root, 'dist'))
const hits = []
for (const file of files) {
  const text = readFileSync(file, 'utf8')
  for (const marker of FORBIDDEN) {
    if (text.includes(marker)) hits.push(`${file.slice(root.length + 1)} ← ${marker}`)
  }
}

const modePattern = /\/api\/v1[\s\S]{0,160}?=(\s*)"(mock|real)"/
const modes = new Set()
for (const file of files) {
  const found = modePattern.exec(readFileSync(file, 'utf8'))
  if (found) modes.add(found[2])
}
if (modes.size === 0) hits.push('数据源常量未找到：确认 api/index.ts 的 dataMode 仍在入口依赖链上')
else if (modes.has('mock')) hits.push('数据源常量含 mock：生产包必须固定为 real')

if (hits.length > 0) {
  console.error('[demo-boundary] 生产包含演示数据或未切真实后端：')
  for (const hit of hits) console.error(`  - ${hit}`)
  process.exit(1)
}

console.log(`[demo-boundary] 通过：${files.length} 个产物文件无演示标记，数据源 real`)
