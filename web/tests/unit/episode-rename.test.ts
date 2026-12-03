import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const page = readFileSync(resolve(__dirname, '../../src/views/post/episodes/index.vue'), 'utf8')
const service = readFileSync(resolve(__dirname, '../../src/services/post/index.ts'), 'utf8')

describe('分集改片名', () => {
  it('抽屉里有改片名入口，缺创作权限时置灰并写明去哪儿授', () => {
    expect(page).toContain('改片名')
    expect(page).toContain('postApi.updateEpisode(')
    expect(page).toContain("permissionHint('creation.write')")
    expect(page).toContain(':disabled="!canRename"')
  })

  it('只提交要改的字段，不把集号与状态一起发出去', () => {
    expect(service).toContain('http.patch<Row>(`/episodes/')
    const block = service.slice(service.indexOf('updateEpisode:'), service.indexOf('outputEpisode:'))
    expect(block).toContain('if (payload.title !== undefined) body.title = payload.title')
    expect(block).not.toContain('episode_number')
    expect(block).not.toContain('status')
  })

  it('弹窗里片名必填，并带上当前片名与简介', () => {
    expect(page).toContain('key: \'title\'')
    expect(page).toContain('required: true')
    expect(page).toContain('key: \'synopsis\'')
    expect(page).toContain('value: String(row.title')
  })
})
