import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * S4·WSP-12：演示态下线后的回归守卫。
 *
 * 工作台不允许再有“点一下给一句预览提示”的分支：这类分支会让真实失败被掩盖。
 * 这里直接扫源码，发现演示事件、演示提示文案即失败；新增页面若要临时占位，
 * 只能给出禁用状态与原因，不能伪造回执。
 */
const ROOT = join(process.cwd(), 'src')
const FORBIDDEN = [
  "emit('demo'",
  '@demo',
  '布局预览',
  '尚未接入后端裁决',
  '演示态',
  '演示数据源',
]

function walk(dir: string): string[] {
  const files: string[] = []
  for (const name of readdirSync(dir)) {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) files.push(...walk(path))
    else if (/\.(vue|ts)$/.test(name)) files.push(path)
  }
  return files
}

describe('演示态已下线', () => {
  it('源码里不再出现演示事件与演示提示', () => {
    const hits: string[] = []
    for (const file of walk(ROOT)) {
      const text = readFileSync(file, 'utf8')
      for (const token of FORBIDDEN) {
        if (text.includes(token)) hits.push(`${file.replace(ROOT, 'src')}: ${token}`)
      }
    }
    expect(hits).toEqual([])
  })

  it('工作台每个阶段都有真实的读取与动作入口', () => {
    const page = readFileSync(join(ROOT, 'views/workspace/create/index.vue'), 'utf8')
    for (const call of [
      'workbenchApi.load(',
      'workbenchApi.videoStage(',
      'workbenchApi.voiceStage(',
      'workbenchApi.cutStage(',
      'workbenchApi.renderEpisode(',
      'workbenchApi.outputs(',
    ]) {
      expect(page).toContain(call)
    }
  })
})
