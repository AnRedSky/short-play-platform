import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

/**
 * 登录账号字段的校验口径护栏：后端把账号当普通字符串收（三到三百二十字符），
 * 允许工号这类非邮箱账号；前端若改回原生邮箱校验，这类账号会在页面上提交不了，
 * 且浏览器只弹一个原生气泡、页面不给任何原因。这里钉住“账号不按邮箱校验”。
 */
const source = readFileSync(resolve(__dirname, '../../src/views/login/index.vue'), 'utf8')

function accountInput(): string {
  const match = source.match(/<input\s+[^>]*v-model\.trim="email"[\s\S]*?\/>/)
  if (!match) throw new Error('登录页找不到账号输入框')
  return match[0]
}

describe('登录账号字段', () => {
  it('账号不按邮箱类型校验，工号类账号也能提交', () => {
    const input = accountInput()
    expect(input).toContain('type="text"')
    expect(input).not.toContain('type="email"')
  })

  it('账号仍保留必填与账号自动填充', () => {
    const input = accountInput()
    expect(input).toContain('required')
    expect(input).toContain('autocomplete="username"')
  })

  it('表单仍走回车提交且不整页刷新', () => {
    expect(source).toContain('@submit.prevent="submit"')
  })
})
