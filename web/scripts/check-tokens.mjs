/**
 * 令牌自检：组件里引用的每个 CSS 自定义属性，都必须在主题文件里真的定义过。
 *
 * 为什么需要它：未定义的自定义属性会让整条声明失效，颜色退回继承色——告警色、通过色就这么静默消失，
 * 页面看着「正常」但状态看不出来。所以把「引用了没定义」变成一条可拦截的检查。
 *
 * 用法：node scripts/check-tokens.mjs
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'

const ROOT = path.resolve(import.meta.dirname, '..')
const SRC = path.join(ROOT, 'src')

/** 允许引用的外部/局部变量（不是主题令牌，或由运行时注入）。 */
const ALLOWED = new Set(['--tw-ring-color'])

async function walk(dir) {
  const rows = await fs.readdir(dir, { withFileTypes: true })
  const files = []
  for (const row of rows) {
    const full = path.join(dir, row.name)
    if (row.isDirectory()) files.push(...(await walk(full)))
    else if (/\.(vue|css|ts)$/.test(row.name)) files.push(full)
  }
  return files
}

const files = await walk(SRC)
const defined = new Set()
const used = new Map()

for (const file of files) {
  const code = await fs.readFile(file, 'utf8')
  for (const match of code.matchAll(/(--[a-zA-Z0-9-]+)\s*:/g)) defined.add(match[1])
  for (const match of code.matchAll(/var\(\s*(--[a-zA-Z0-9-]+)/g)) {
    const name = match[1]
    if (!used.has(name)) used.set(name, new Set())
    used.get(name).add(path.relative(ROOT, file))
  }
}

const missing = [...used.entries()]
  .filter(([name]) => !defined.has(name) && !ALLOWED.has(name))
  .map(([name, where]) => ({ name, where: [...where] }))

if (missing.length) {
  console.error(`[tokens] 有 ${missing.length} 个自定义属性被引用但没有定义：`)
  for (const row of missing) console.error(`  ${row.name} ← ${row.where.slice(0, 3).join('、')}`)
  process.exit(1)
}

console.log(`[tokens] 通过：引用 ${used.size} 个自定义属性，全部有定义`)
