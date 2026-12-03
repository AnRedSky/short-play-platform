import { describe, expect, it } from 'vitest'
import { checklistNote } from '../../src/composables/deliveryChecklist'

const ready = (item: string, required = true) => ({ item, status: '已就绪', required })
const pending = (item: string, required = false) => ({ item, status: '待补充', required })

describe('交付清单折叠说明', () => {
  it('每一项都就绪时才说全部就绪', () => {
    const note = checklistNote([ready('完整短剧成片'), ready('质检报告')])
    expect(note.text).toBe('2 项交付物均已就绪；展开明细可核对交付物与必需标记。')
  })

  it('必需项齐备但有非必需缺口时，说明缺口而不是说全部就绪', () => {
    const note = checklistNote([
      ready('完整短剧成片'),
      ready('质检报告'),
      pending('封面与宣传素材'),
      pending('交付清单与校验摘要'),
    ])
    expect(note.ready).toBe(2)
    expect(note.total).toBe(4)
    expect(note.text).toContain('必需项已齐备')
    expect(note.text).toContain('另有 2 项待补充（封面与宣传素材、交付清单与校验摘要）')
    expect(note.text).not.toContain('4 项交付物均已就绪')
  })

  it('清单为空时不承诺全部就绪', () => {
    expect(checklistNote([]).text).toBe('交付清单还没有生成')
  })

  it('已交付的项目不再说可以放行，说法落在冻结事实上', () => {
    const note = checklistNote(
      [ready('完整短剧成片'), ready('终审通过'), pending('封面与宣传素材')],
      { delivered: true },
    )
    expect(note.text).toContain('这一版交付包已冻结')
    expect(note.text).toContain('封面与宣传素材')
    expect(note.text).not.toContain('可以放行交付')
  })

  it('已交付且每项都齐备时说明已随包冻结', () => {
    const note = checklistNote([ready('完整短剧成片'), ready('终审通过')], { delivered: true })
    expect(note.text).toBe('2 项交付物全部就绪，已随交付包冻结。展开明细可核对。')
  })
})
