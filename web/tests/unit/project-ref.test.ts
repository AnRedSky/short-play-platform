import { describe, expect, it, beforeAll } from 'vitest'
import {
  markProjectRefsReady,
  projectCodeOf,
  projectRef,
  rememberProject,
  resolveProjectPath,
} from '../../src/services/projects/registry'

describe('项目路径解析', () => {
  // 外壳取过项目列表这件事在这里先放行，否则解析会等满一次启动竞态的窗口。
  beforeAll(() => {
    markProjectRefsReady()
    rememberProject({ id: 'WSP03CHECK', record_id: '402ae702-8080-4277-8f6a-39434e7d77ad' })
  })

  it('项目段为空时直接说明缺什么，不发请求', async () => {
    await expect(resolveProjectPath('/projects//summary')).rejects.toThrow('还没有选定项目')
    await expect(resolveProjectPath('/projects//workflow')).rejects.toThrow('先在项目列表里选择')
  })

  it('项目列表本身与其它路径不受影响', async () => {
    await expect(resolveProjectPath('/projects')).resolves.toBe('/projects')
    await expect(resolveProjectPath('/audit-logs')).resolves.toBe('/audit-logs')
    await expect(resolveProjectPath('/projects/6dc416cf-2c32-4d67-85e2-74e820471b9a/summary')).resolves.toBe(
      '/projects/6dc416cf-2c32-4d67-85e2-74e820471b9a/summary',
    )
  })

  it('业务编号与内部编号互查：顶栏下拉与地址栏才能对上同一个项目', () => {
    expect(projectRef('WSP03CHECK')).toBe('402ae702-8080-4277-8f6a-39434e7d77ad')
    expect(projectCodeOf('402ae702-8080-4277-8f6a-39434e7d77ad')).toBe('WSP03CHECK')
    // 已经是内部编号或本来就不认识的编号原样返回，不做猜测。
    expect(projectRef('402ae702-8080-4277-8f6a-39434e7d77ad')).toBe('402ae702-8080-4277-8f6a-39434e7d77ad')
    expect(projectCodeOf('UNKNOWN')).toBe('UNKNOWN')
  })
})
