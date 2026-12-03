import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { finalReviewed } from '../../src/composables/postGate'

const page = readFileSync(resolve(__dirname, '../../src/views/post/delivery/index.vue'), 'utf8')

describe('交付页的终审前置', () => {
  it('已完成、已交付、已归档都算已过终审', () => {
    expect(finalReviewed({ status: '已完成' })).toBe(true)
    expect(finalReviewed({ status: '已交付' })).toBe(true)
    expect(finalReviewed({ status: '已归档' })).toBe(true)
  })

  it('还在后期或待终审时不算通过', () => {
    expect(finalReviewed({ status: '后期制作中' })).toBe(false)
    expect(finalReviewed({ status: '待最终审核' })).toBe(false)
    expect(finalReviewed({})).toBe(false)
  })

  it('交付页按这个判定画勾与警告，不再写死「已完成」', () => {
    expect(page).toContain('finalReviewed')
    expect(page).not.toContain("projectStore.current?.status === '已完成' }}\">")
    expect(page).toContain('v-if="!finalReviewed"')
  })

  it('交付包说明不再承诺「重新交付会创建新版本号」', () => {
    // 服务端对同一项目只允许冻结一个交付包，说明必须与实际行为一致。
    expect(page).not.toContain('重新交付会创建新版本号')
    expect(page).toContain('同一项目只冻结一个交付包')
  })

  it('确认框点名接收方，不能悄悄把包交给某个默认对象', () => {
    expect(page).toContain('DELIVERY_RECEIVER')
    expect(page).toContain('交给「${DELIVERY_RECEIVER}」')
  })
})
