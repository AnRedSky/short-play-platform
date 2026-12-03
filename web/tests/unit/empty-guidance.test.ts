import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

/**
 * 空态文案的口径。
 *
 * 实测问题：列表默认空态写「调整筛选条件或稍后重试」——新项目首次进来时根本没有条件可调，
 * 这句话把人引向一个做不到的动作。空态必须分清两件事：库里本来就没有（教怎么建第一条）、
 * 还是筛选没命中（教怎么清条件）。
 */
const root = resolve(__dirname, '../../src/')
const read = (rel: string) => readFileSync(resolve(root, rel), 'utf8')

const table = read('components/ui/DataTable.vue')
const workspace = read('views/workspace/index.vue')
const assets = read('views/assets/index.vue')
const director = read('views/director/index.vue')
const episodes = read('views/post/episodes/index.vue')
const timeline = read('views/post/index.vue')
const delivery = read('views/post/delivery/index.vue')
const quality = read('views/quality/index.vue')
const video = read('views/video/index.vue')

describe('列表默认空态', () => {
  it('默认文案不再只教人调筛选', () => {
    expect(table).not.toContain('调整筛选条件或稍后重试')
    expect(table).toContain('按本页说明创建第一条记录')
  })

  it('默认标题不含「暂无记录」这种不说明任何事的话', () => {
    expect(table).not.toMatch(/emptyTitle: '暂无记录'/)
  })
})

describe('有筛选的页面按条件收窄切换文案', () => {
  it.each([
    ['工作台', workspace],
    ['素材库', assets],
    ['镜头契约', director],
  ])('%s 用 narrowed 判断是否收窄过条件', (_name, source) => {
    expect(source).toMatch(/const onlyNarrowed = computed/)
    expect(source).toMatch(/onlyNarrowed[\s\S]{0,400}清空/)
  })

  it('工作台把文案接到表格上', () => {
    expect(workspace).toContain(':empty-title="emptyTitle"')
    expect(workspace).toContain(':empty-hint="emptyHint"')
  })
})

describe('生产链页面说清第一条从哪来', () => {
  it.each([
    ['时间线', timeline],
    ['交付包', delivery],
    ['质量报告', quality],
  ])('%s 传了首条引导文案', (_name, source) => {
    expect(source).toMatch(/empty-title="[^"]+"/)
    expect(source).toMatch(/empty-hint="[^"]+"/)
  })

  it('分集空态指向分集规划，而不是让人调筛选', () => {
    // 分集空态按「有没有时间线」分两种说法，文案收在口径模块里，页面只传算出来的那句。
    expect(episodes).toContain(':empty-hint="emptyCopy.hint"')
    const emptyCopy = read('composables/episodeEmpty.ts')
    expect(emptyCopy).toContain('剧本')
    expect(emptyCopy).toContain('分集规划')
    expect(emptyCopy).not.toContain('筛选')
  })

  it('交付空态说明放行条件', () => {
    expect(delivery).toMatch(/empty-hint="[^"]*已完成[^"]*"/)
  })
})

describe('看板分栏空态', () => {
  it('每一栏都有各自的说明，不再统一写「切换集数」', () => {
    expect(video).not.toContain('切换集数或等待任务进入该状态')
    expect(video).toMatch(/columnEmpty: Record<string, \{ title: string; desc: string \}>/)
    ;['待执行', '排队中', '执行中', '失败', '已完成'].forEach((status) => {
      expect(video).toContain(`${status}: { title:`)
    })
  })
})
