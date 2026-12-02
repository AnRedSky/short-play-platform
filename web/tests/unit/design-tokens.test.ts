import { describe, expect, it } from 'vitest'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'

/**
 * 设计令牌的可读性护栏。
 *
 * 两条口径都来自暗色主题自己写下的承诺：文字与底色的对比度必须过 WCAG AA
 * （正文小字 4.5:1，控件边界与焦点 3:1）；「禁用色」只允许出现在禁用或占位语境里。
 * 任何一条失守，页面上读不清的地方就会先出现在这里，而不是等用户在暗色屏幕上撞见。
 */
const STYLE_ROOT = resolve(__dirname, '../../src/styles')
const SRC_ROOT = resolve(__dirname, '../../src')

const theme = readFileSync(join(STYLE_ROOT, 'theme.dark.css'), 'utf8')

function token(name: string): string {
  const match = new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6});`).exec(theme)
  if (!match) throw new Error(`令牌缺失：${name}`)
  return match[1]
}

function channel(value: number): number {
  const v = value / 255
  return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
}

function luminance(hex: string): number {
  return (
    0.2126 * channel(parseInt(hex.slice(1, 3), 16)) +
    0.7152 * channel(parseInt(hex.slice(3, 5), 16)) +
    0.0722 * channel(parseInt(hex.slice(5, 7), 16))
  )
}

function contrast(fg: string, bg: string): number {
  const [a, b] = [luminance(fg), luminance(bg)].sort((x, y) => y - x)
  return (a + 0.05) / (b + 0.05)
}

const PAIRS: Array<[string, string, number, string]> = [
  ['ds-text-primary', 'ds-surface-1', 4.5, '正文压在卡片上'],
  ['ds-text-primary', 'ds-bg', 4.5, '正文压在页面底色上'],
  ['ds-text-secondary', 'ds-surface-1', 4.5, '次要文字压在卡片上'],
  ['ds-text-secondary', 'ds-surface-2', 4.5, '次要文字压在次级区块上'],
  ['ds-text-muted', 'ds-surface-1', 4.5, '说明文字压在卡片上'],
  ['ds-text-muted', 'ds-surface-3', 4.5, '说明文字压在输入底色上'],
  ['ds-on-interactive', 'ds-interactive', 4.5, '按钮文字压在主交互色上'],
  ['ds-border-strong', 'ds-surface-1', 3, '控件边界与焦点描边'],
]

describe('暗色主题的可读性下限', () => {
  it.each(PAIRS)('%s / %s 达到 %s:1（%s）', (fg, bg, need) => {
    expect(contrast(token(fg), token(bg))).toBeGreaterThanOrEqual(need)
  })

  it('禁用语境判定本身有效（自证不会把所有写法都放过）', () => {
    const disabledContext = /disabled|placeholder|aria-disabled|is-off/i
    expect(disabledContext.test('.ds-btn:disabled {')).toBe(true)
    expect(disabledContext.test('.search::placeholder, .field::placeholder {')).toBe(true)
    expect(disabledContext.test('.stat-hint {')).toBe(false)
  })

  it('禁用色只出现在禁用或占位语境里', () => {
    const offenders: string[] = []
    const disabledContext = /disabled|placeholder|aria-disabled|is-off/i

    const walk = (dir: string): string[] => {
      const found: string[] = []
      for (const name of readdirSync(dir)) {
        const full = join(dir, name)
        if (statSync(full).isDirectory()) {
          found.push(...walk(full))
        } else if (/\.(vue|css)$/.test(name)) {
          found.push(full)
        }
      }
      return found
    }

    for (const file of walk(SRC_ROOT)) {
      const lines = readFileSync(file, 'utf8').split('\n')
      lines.forEach((line, index) => {
        if (!line.includes('var(--ds-text-disabled)')) return
        // 令牌自身的别名映射不算用法，例如 --faint: var(--ds-text-disabled)
        if (/^\s*--[\w-]+\s*:/.test(line)) return
        let selector = ''
        for (let back = index; back >= Math.max(index - 25, 0); back -= 1) {
          if (lines[back].trimEnd().endsWith('{')) {
            selector = lines[back]
            break
          }
        }
        if (!disabledContext.test(selector)) {
          offenders.push(`${file.replace(SRC_ROOT, 'src')}:${index + 1} ${selector.trim()}`)
        }
      })
    }

    expect(offenders).toEqual([])
  })
})
