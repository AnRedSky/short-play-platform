import { describe, expect, it } from 'vitest'
import { validatePasswordDraft, validateProfileDraft } from '../../src/components/settings/accountValidation'

describe('个人资料校验', () => {
  it('姓名去空格后不能为空', () => {
    expect(validateProfileDraft({ fullName: '   ', nickname: '' })).toBe('姓名不能为空')
  })

  it('姓名最多 200 字符', () => {
    expect(validateProfileDraft({ fullName: '名'.repeat(201), nickname: '' })).toBe('姓名不能超过 200 个字符')
    expect(validateProfileDraft({ fullName: '名'.repeat(200), nickname: '' })).toBe('')
  })

  it('昵称最多 60 字符，允许留空', () => {
    expect(validateProfileDraft({ fullName: '林晚', nickname: '晚'.repeat(61) })).toBe('昵称不能超过 60 个字符')
    expect(validateProfileDraft({ fullName: '林晚', nickname: '' })).toBe('')
  })
})

describe('密码校验', () => {
  const valid = { current: 'OldPassword1', next: 'NewPassword1', confirm: 'NewPassword1' }

  it('当前密码、新密码与确认都必须填写', () => {
    expect(validatePasswordDraft({ ...valid, current: '' }, 10)).toBe('请输入当前密码')
    expect(validatePasswordDraft({ ...valid, next: '' }, 10)).toBe('请输入新密码')
    expect(validatePasswordDraft({ ...valid, confirm: '' }, 10)).toBe('两次输入的新密码不一致')
  })

  it('新密码遵守后端最小长度', () => {
    expect(validatePasswordDraft({ ...valid, next: 'short', confirm: 'short' }, 10)).toBe('新密码至少需要 10 个字符')
  })

  it('新密码不能复用当前密码', () => {
    expect(
      validatePasswordDraft({ current: 'SamePassword1', next: 'SamePassword1', confirm: 'SamePassword1' }, 10),
    ).toBe('新密码不能与当前密码相同')
  })

  it('两次输入必须完全一致', () => {
    expect(validatePasswordDraft({ ...valid, confirm: 'NewPassword2' }, 10)).toBe('两次输入的新密码不一致')
  })

  it('合法输入通过', () => {
    expect(validatePasswordDraft(valid, 10)).toBe('')
  })
})
