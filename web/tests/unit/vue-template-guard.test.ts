import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

/**
 * 模板属性重名护栏：同一个标签里写两遍同名属性，浏览器与 Vue 编译器不会报错提示到页面上，
 * 而是让整页编译失败（Vite 直接 500），类型检查也看不出来。这里按源码扫描钉住这一类问题。
 */
const ROOT = resolve(__dirname, '../../src')

function vueFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = join(dir, entry.name)
    if (entry.isDirectory()) return vueFiles(full)
    return entry.name.endsWith('.vue') ? [full] : []
  })
}

/** 取出一段源码里的所有开始标签（含多行写法），只看模板；脚本段的泛型写法不是标签。 */
function startTags(source: string): string[] {
  const template = source
    .replace(/<script[\s\S]*?<\/script>/g, '')
    .replace(/<style[\s\S]*?<\/style>/g, '')
    .replace(/<!--[\s\S]*?-->/g, '')
  return template.match(/<[A-Za-z][^<>]*>/g) ?? []
}

/** 拆出标签里的属性名；引号内的空格与符号不算分隔。 */
function attributeNames(tag: string): string[] {
  const body = tag.replace(/^<[A-Za-z][\w.-]*/, '').replace(/\/?>$/, '')
  const names: string[] = []
  let index = 0
  while (index < body.length) {
    while (index < body.length && /\s/.test(body[index])) index += 1
    if (index >= body.length) break
    let name = ''
    while (index < body.length && !/[\s=]/.test(body[index])) {
      name += body[index]
      index += 1
    }
    while (index < body.length && /\s/.test(body[index])) index += 1
    if (body[index] === '=') {
      index += 1
      while (index < body.length && /\s/.test(body[index])) index += 1
      const quote = body[index]
      if (quote === '"' || quote === "'") {
        const end = body.indexOf(quote, index + 1)
        index = end === -1 ? body.length : end + 1
      } else {
        while (index < body.length && !/\s/.test(body[index])) index += 1
      }
    }
    if (name && !name.startsWith('v-bind') && name !== 'class' && name !== 'style') names.push(name)
  }
  return names
}

function duplicatesIn(source: string): string[] {
  const problems: string[] = []
  for (const tag of startTags(source)) {
    const seen = new Set<string>()
    for (const name of attributeNames(tag)) {
      if (seen.has(name)) {
        problems.push(tag.slice(0, 80))
        break
      }
      seen.add(name)
    }
  }
  return problems
}

describe('Vue 模板属性', () => {
  it('同一个标签里不出现同名属性', () => {
    const problems: string[] = []
    for (const file of vueFiles(ROOT)) {
      for (const tag of duplicatesIn(readFileSync(file, 'utf8'))) {
        problems.push(`${file.replace(ROOT, 'src')} → ${tag}`)
      }
    }
    expect(problems).toEqual([])
  })

  it('重名属性确实会被认出来', () => {
    const broken = `<template>
      <EditTimeline
        :busy="exporting"
        @select="selectShot"
        @select="selectShot"
        @toggle="collapsed = !collapsed"
      />
    </template>`
    expect(duplicatesIn(broken)).toHaveLength(1)

    const fine = `<template><div class="a" :title="'x y'">文案</div></template>`
    expect(duplicatesIn(fine)).toEqual([])
  })
})
