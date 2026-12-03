import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

/**
 * 键盘与动效偏好的护栏。
 *
 * 三条口径都是「鼠标用户看不出、键盘用户直接用不了」的那类问题：
 * 可点的表格行必须能用键盘到达并激活；聚焦后必须有看得见的环；
 * 系统开了「减少动态效果」时全站要给兜底，而不是靠逐个组件记得写。
 */
const table = readFileSync(resolve(__dirname, '../../src/components/ui/DataTable.vue'), 'utf8')
const appCss = readFileSync(resolve(__dirname, '../../src/styles/app.css'), 'utf8')
const themeCss = readFileSync(resolve(__dirname, '../../src/styles/theme.dark.css'), 'utf8')

describe('可点整行的键盘入口', () => {
  it('可点行带 tabindex，能进 Tab 序列', () => {
    expect(table).toMatch(/:tabindex="clickable \? 0 : undefined"/)
  })

  it('回车与空格都能激活当前行', () => {
    expect(table).toContain('@keydown="onRowKeydown($event, row)"')
    expect(table).toContain("event.key !== 'Enter'")
    expect(table).toContain("event.key !== ' '")
    expect(table).toContain("emit('row-click', row)")
  })

  it('激活时阻止默认行为，避免空格顺带滚页', () => {
    expect(table).toMatch(/onRowKeydown[\s\S]{0,400}event\.preventDefault\(\)/)
  })

  it('不使用按键修饰符绑定激活（真实回车下修饰符收不到回调）', () => {
    expect(table).not.toContain('@keydown.enter=')
  })

  it('焦点环画在行内，不会被表格滚动容器裁掉', () => {
    expect(appCss).toMatch(/\.row-click:focus-visible\s*\{[^}]*outline:\s*2px solid/)
    expect(appCss).toMatch(/\.row-click:focus-visible\s*\{[^}]*outline-offset:\s*-2px/)
  })
})

describe('动效偏好兜底', () => {
  it('全站压缩动效时长与迭代次数的规则存在', () => {
    expect(themeCss).toMatch(/@media \(prefers-reduced-motion: reduce\)/)
    expect(themeCss).toMatch(/animation-duration:\s*0\.001ms !important/)
    expect(themeCss).toMatch(/transition-duration:\s*0\.001ms !important/)
    expect(themeCss).toMatch(/scroll-behavior:\s*auto !important/)
  })

  it('兜底规则只压时长，不改动效定义（关掉偏好即恢复）', () => {
    expect(themeCss).not.toMatch(/prefers-reduced-motion[\s\S]{0,600}animation-name:\s*none/)
  })
})

describe('侧栏可点的汇总行', () => {
  const page = readFileSync(resolve(__dirname, '../../src/views/SpecPage.vue'), 'utf8')

  it('可点行渲染成真正的按钮，键盘能 Tab 到并回车触发', () => {
    expect(page).toContain(':is="item.run ? \'button\' : \'div\'"')
    expect(page).toContain(':type="item.run ? \'button\' : undefined"')
    expect(page).toContain('@click="item.run ? item.run() : undefined"')
  })

  it('按钮化后仍有可见焦点与足够的点击高度', () => {
    expect(appCss).toContain('.list-row-action:focus-visible { outline: 2px solid var(--ds-interactive)')
    expect(appCss).toMatch(/\.list-row-action\s*\{[^}]*min-height:\s*28px/)
  })
})
