#!/usr/bin/env node
/**
 * 门禁：生产构建产物不得携带演示数据。
 *
 * 演示传输层（`src/mock`）已整体下线，这里守的是"别被重新引回来"：
 * 产物里出现演示项目编号、演示持久化键、演示兜底文案或演示处理器特征串，
 * 就说明某条引用链又把演示数据打进了主包。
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
  'sp_studio_identity',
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

// 演示层曾经单独成块（chunk 名 demo）；重新出现说明构建又把它打了进来。
const demoChunks = files.filter((file) => /[\\/]assets[\\/]demo-.*\.js$/.test(file))
if (demoChunks.length > 0) hits.push(`产物出现演示块：${demoChunks.map((file) => file.slice(root.length + 1)).join(', ')}`)

if (hits.length > 0) {
  console.error('[demo-boundary] 生产包含演示数据：')
  for (const hit of hits) console.error(`  - ${hit}`)
  process.exit(1)
}

console.log(`[demo-boundary] 通过：${files.length} 个产物文件无演示标记，也没有演示块`)
