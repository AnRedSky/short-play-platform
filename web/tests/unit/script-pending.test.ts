/**
 * S3·SCR-18：审核待处理项清单的页面口径。
 *
 * 清单要分类、要能点、要有位置；清单不空时审核按钮不能放行，数据脏也不能把页面打挂。
 */
import { describe, expect, it } from 'vitest'

import {
  canSubmitReview,
  jumpLabel,
  toPendingView,
} from '../../src/views/workspace/create/domain/script-pending'

const RAW = {
  version_id: 'v-3',
  items: [
    {
      code: 'DIALOGUE_WITHOUT_SPEAKER',
      level: '阻断',
      title: '对白未绑定人物',
      detail: '第 2 段对白没有写说话人',
      target: { kind: 'block', block_number: 2, scene_number: 1, block_id: 'b-2', scene_id: 's-1' },
    },
    {
      code: 'EMPTY_SCENE',
      level: '阻断',
      title: '空场次',
      detail: '第 3 场没有任何正文内容',
      target: { kind: 'scene', scene_number: 3, scene_id: 's-3' },
    },
    {
      code: 'DIALOGUE_WITHOUT_SPEAKER',
      level: '阻断',
      title: '对白未绑定人物',
      detail: '第 4 段对白没有写说话人',
      target: { kind: 'block', block_number: 4, scene_number: 2 },
    },
    {
      code: 'OVER_DURATION',
      level: '阻断',
      title: '整集超时长',
      detail: '整集正文预估 420 秒',
      target: { kind: 'version', estimated_seconds: 420 },
    },
  ],
  total: 4,
  counts: { DIALOGUE_WITHOUT_SPEAKER: 2, EMPTY_SCENE: 1, OVER_DURATION: 1 },
  blocking: true,
}

describe('待处理项清单视图', () => {
  it('按三类分组并保持固定顺序', () => {
    const view = toPendingView(RAW)
    expect(view.total).toBe(4)
    expect(view.blocking).toBe(true)
    expect(view.groups.map((group) => group.label)).toEqual(['未绑定人物', '空场次', '超时长'])
    expect(view.groups[0].items).toHaveLength(2)
    expect(view.headline).toBe('还有 4 项待处理，改完再提交审核')
  })

  it('条目给出可跳转的位置描述', () => {
    const view = toPendingView(RAW)
    const first = view.groups[0].items[0]
    expect(jumpLabel(first)).toBe('第 1 场 · 第 2 段')
    expect(jumpLabel(view.groups[1].items[0])).toBe('第 3 场')
    expect(jumpLabel(view.groups[2].items[0])).toBe('整集')
    expect(first.target.blockId).toBe('b-2')
    expect(view.groups[2].items[0].target.estimatedSeconds).toBe(420)
  })

  it('清单为空时允许提交审核', () => {
    const view = toPendingView({ items: [], total: 0, blocking: false })
    expect(view.headline).toBe('没有待处理项，可以提交审核')
    expect(canSubmitReview(view)).toBe(true)
  })

  it('清单非空或还没拉到时都不放行', () => {
    expect(canSubmitReview(toPendingView(RAW))).toBe(false)
    expect(canSubmitReview(null)).toBe(false)
  })

  it('脏数据按空清单处理', () => {
    expect(toPendingView(undefined).total).toBe(0)
    expect(toPendingView({ items: 'oops' }).total).toBe(0)
  })
})
