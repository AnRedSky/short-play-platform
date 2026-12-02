import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import {
  PERMISSION_LABELS,
  ROLE_LABELS,
  ROLE_PERMISSIONS,
  isReadOnlyPermissions,
  permissionHint,
  permissionLabel,
  rolesForPermission,
} from '../../src/config/permissions'

function read(path: string) {
  return readFileSync(resolve(__dirname, '../..', path), 'utf-8')
}

/** 后端角色常量是唯一授权口径：前端的中文表与它逐项对齐，避免界面说错权限。 */
const backend = read('../src/app/domains/roles/constants.py')

function backendCatalog(): string[] {
  const block = backend.slice(backend.indexOf('PERMISSION_CATALOG'), backend.indexOf('ALL_PERMISSIONS'))
  return [...block.matchAll(/^\s{4}"([a-z]+\.[a-z]+)":/gm)].map((match) => match[1])
}

function backendRoles(): Record<string, string[]> {
  const block = backend.slice(backend.indexOf('_IDENTITY_TEMPLATES'), backend.indexOf('ROLE_TEMPLATES'))
  const roles: Record<string, string[]> = {}
  for (const match of block.matchAll(/"(\w+)": \[([\s\S]*?)\],/g)) {
    roles[match[1]] = [...match[2].matchAll(/"([a-z]+\.[a-z]+)"/g)].map((item) => item[1])
  }
  // 后端单独把 administrator 定义成「全部权限码」，这里按同一口径补上。
  roles.administrator = backendCatalog()
  return roles
}

describe('权限中文口径与后端一致', () => {
  it('后端目录里的每个权限都有中文名，前端不多也不少', () => {
    const catalog = backendCatalog()
    expect(catalog.length).toBe(36)
    expect(Object.keys(PERMISSION_LABELS).sort()).toEqual([...catalog].sort())
    for (const code of catalog) expect(permissionLabel(code)).not.toBe(code)
  })

  it('每个角色持有的权限与后端模板逐项一致', () => {
    const roles = backendRoles()
    expect(Object.keys(roles).sort()).toEqual(Object.keys(ROLE_PERMISSIONS).sort())
    for (const [role, permissions] of Object.entries(roles)) {
      expect(ROLE_PERMISSIONS[role].slice().sort(), `${role} 权限与后端不一致`).toEqual(permissions.slice().sort())
    }
  })

  it('每个权限都能指到具体角色，角色也都有中文名', () => {
    for (const code of Object.keys(PERMISSION_LABELS)) {
      expect(rolesForPermission(code).length, `${code} 没有角色持有`).toBeGreaterThan(0)
    }
    for (const role of Object.keys(ROLE_PERMISSIONS)) expect(ROLE_LABELS[role]).toBeTruthy()
  })
})

describe('缺权限时的话术', () => {
  it('一句话里同时有权限名、权限码、持有角色与申请入口', () => {
    const hint = permissionHint('delivery.execute')
    expect(hint).toContain('生成并交付成片')
    expect(hint).toContain('delivery.execute')
    expect(hint).toContain('项目负责人')
    expect(hint).toContain('组织与成员 · 角色与权限')
  })

  it('候选权限用「或」连起来，不写成并列的多个句子', () => {
    const hint = permissionHint(['analytics.own', 'analytics.read'])
    expect(hint).toContain('或')
    expect(hint.match(/需要/g)?.length).toBe(1)
  })

  it('只读身份按「有没有写入类权限」判定', () => {
    expect(isReadOnlyPermissions(ROLE_PERMISSIONS.auditor)).toBe(true)
    expect(isReadOnlyPermissions(ROLE_PERMISSIONS.owner)).toBe(false)
    expect(isReadOnlyPermissions(ROLE_PERMISSIONS.staff)).toBe(false)
  })
})

describe('界面上的权限表述', () => {
  it('规格页保留无权限动作，并给出缺权限说明', () => {
    const text = read('src/views/SpecPage.vue')
    expect(text).toContain('actionDenied')
    expect(text).toContain('rowActions(row)')
    expect(text).not.toContain('filter((action) => !action.permission || session.can(action.permission))')
    expect(text).toContain('class="perm-note"')
    expect(text).toContain('permissionHint(action.permission)')
  })

  it.each([
    'src/views/video/index.vue',
    'src/views/post/index.vue',
    'src/views/post/episodes/index.vue',
    'src/views/post/delivery/index.vue',
    'src/views/post/review/index.vue',
    'src/views/quality/index.vue',
    'src/views/director/index.vue',
    'src/views/workspace/index.vue',
    'src/views/assets/index.vue',
    'src/views/analytics/index.vue',
  ])('%s 的写入按钮不再因为缺权限而消失', (file) => {
    const text = read(file)
    expect(text).toContain('permissionHint')
    // 写操作按钮一律不得再用「没权限就不渲染」的写法。
    for (const match of text.matchAll(/<button[^>]*v-if="session\.can\('([a-z.]+)'\)"[^>]*>/g)) {
      throw new Error(`${file} 仍有按权限隐藏的按钮：${match[1]}`)
    }
  })

  it('顶栏对只读身份有明确标注', () => {
    const text = read('src/layouts/AppTopbar.vue')
    expect(text).toContain('只读身份')
    expect(text).toContain('isReadOnlyPermissions')
    expect(text).toContain('class="read-only-pill"')
  })
})
