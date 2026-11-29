import { describe, expect, it } from 'vitest'
import { analyzeImport, buildIdeaProposal, buildImportedStoryPlan, buildStoryPlan } from '../../src/views/workspace/create/entry'

describe('创作入口内容分析', () => {
  it('一句话灵感形成同一套故事创意方案', () => {
    const proposal = buildIdeaProposal('一个总替别人写信的女孩，收到了一封写给自己的旧信。', false)
    expect(proposal.premise).toContain('替别人写信')
    expect(proposal.title).toBeTruthy()
    expect(proposal.hook).toContain('反常结果')
  })

  it('只有叙述没有分场对白时进入故事创作', () => {
    const text = '雾城连续下了七天雨。林晚替陌生人写信，却在邮局遇见一封写给自己的旧信。'.repeat(20)
    const result = analyzeImport(text, 'story')
    expect(result.target).toBe('story')
    expect(result.label).toBe('故事创作')
    expect(result.score).toBeGreaterThanOrEqual(24)
    expect(result.drafts).toHaveLength(0)
  })

  it('有集次和场次但未形成完整对白时进入分集规划', () => {
    const text = ['第1集 开端', '内景 咖啡馆 夜', '林晚：你来了。', '第2集 追踪', '外景 街道 日', '周屿：别回头。'].join('\n')
    const result = analyzeImport(text, 'story')
    expect(result.target).toBe('episode')
    expect(result.label).toBe('分集规划')
    expect(result.stats.episodes).toBe(2)
    expect(result.stats.scenes).toBe(2)
  })

  it('有集次、场次和对白时直接进入分集剧本', () => {
    const script = [
      '第1集 雾夜来信', '内景 咖啡馆 夜', '林晚：你终于来了。', '周屿：我来拿回那封信。', '林晚：信不是我写的。', '周屿：可字迹是你的。',
      '第2集 旧地址', '外景 旧公寓 日', '林晚：门牌号对不上。', '周屿：对不上才是线索。', '林晚：你在骗我。', '周屿：我在试探你。',
      '第3集 公开对峙', '内景 邮局 日', '周屿：当众打开它。', '林晚：你会后悔。', '周屿：我已经后悔了。', '林晚：那就别打开。',
    ].join('\n')
    const result = analyzeImport(script, 'script')
    expect(result.target).toBe('script')
    expect(result.label).toBe('分集剧本')
    expect(result.stats.episodes).toBe(3)
    expect(result.stats.lines).toBeGreaterThanOrEqual(10)
    expect(result.drafts).toHaveLength(3)
    expect(result.drafts[0].scenes[0].lines[0].char).toBe('林晚')
  })

  it('选定故事方向后生成四段式故事方案', () => {
    const proposal = buildIdeaProposal('一个总替别人写信的女孩，收到了一封写给自己的旧信。', true)
    const plan = buildStoryPlan(proposal, { selling: '双线错认', theme: '被看见', hook: '信里写着明天的日期' })
    expect(plan.background).toContain(proposal.premise)
    expect(plan.mainline).toContain('双线错认')
    expect(plan.conflict).toContain('被看见')
    expect(plan.ending).toContain('信里写着明天的日期')
  })

  it('导入内容确认后生成保留原结构的改编方案', () => {
    const text = ['第1集 开端', '内景 咖啡馆 夜', '林晚：你来了。', '周屿：别回头。', '第2集 追踪', '外景 街道 日'].join('\n')
    const analysis = analyzeImport(text, 'story')
    const plan = buildImportedStoryPlan(analysis, '雾城来信-梗概.txt')
    expect(plan.background).toContain('雾城来信-梗概.txt')
    expect(plan.background).toContain('2 集')
    expect(plan.mainline).toContain(analysis.excerpt)
    expect(plan.ending).toContain('最早出现的异常细节')
  })
})
