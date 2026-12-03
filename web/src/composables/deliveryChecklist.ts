import type { Row } from '../services/types.ts'

export interface ChecklistNote {
  ready: number
  total: number
  /** 折叠态那一句话：必需项齐备不等于每一项都齐备，说法要跟着实际缺口走。 */
  text: string
}

const READY = '已就绪'

/** 交付清单折叠态说明：先把必需项与缺口分开说，再点名还缺哪几项。 */
export function checklistNote(items: Row[]): ChecklistNote {
  const total = items.length
  const ready = items.filter((item) => item.status === READY).length
  const pending = items.filter((item) => item.status !== READY)
  if (!total) {
    return { ready, total, text: '交付清单还没有生成' }
  }
  if (!pending.length) {
    return { ready, total, text: `${total} 项交付物均已就绪；展开明细可核对交付物与必需标记。` }
  }
  const names = pending.map((item) => String(item.item)).join('、')
  return {
    ready,
    total,
    text: `必需项已齐备，可以放行交付；另有 ${pending.length} 项待补充（${names}），不阻断交付，但这一版交付包里不会有它们。展开明细可核对。`,
  }
}
