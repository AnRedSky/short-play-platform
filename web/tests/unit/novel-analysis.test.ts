import { describe, expect, it } from 'vitest'
import { splitNovelChapters } from '../../src/views/workspace/create/domain/novel-import'
import { analyzeNovel } from '../../src/views/workspace/create/domain/novel-analysis'
import { checkStoryGate } from '../../src/views/workspace/create/domain/gates'

const NOVEL = `第一章 雨夜
林晚回到旧城，站台上没有人接她。她攥着一封退回来的信。

第二章 旧信
林晚敲开陆沉的门。陆沉说：“你不该来。”林晚问：“信是谁寄的？”陆沉是林晚的旧友，也是当年案子的目击者。

第三章 空楼
两个人走进那栋空楼。楼道里没有灯，陆沉却停在楼梯口，不肯再往上。

第四章 录音
林晚在办公室找到一台录音机。录音里是她母亲的声音，说的却是十年后的日期。陆沉低声说：“别听了。”

第五章 天台
林晚跑到天台，陆沉追上来拦住她。旧城的灯一盏一盏灭下去，她还是没有等到那个答案。`

describe('小说创作分析', () => {
  const parsed = splitNovelChapters(NOVEL, 4)
  const result = analyzeNovel(parsed.chapters, 4, { fileName: '旧城.txt', genre: '悬疑' })

  it('把七项故事字段写满，并保留章节摘要而非全文', () => {
    for (const key of ['oneLine', 'synopsis', 'theme', 'background', 'mainline', 'conflict', 'ending']) {
      expect(result.story[key], key).toBeTruthy()
    }
    expect(result.story.oneLine.length).toBeGreaterThan(20)
    expect(result.story.synopsis.length).toBeLessThan(1700)
    expect(result.story.events.split('\n')).toHaveLength(5)
    expect(result.story.events).toContain('第1集｜雨夜：')
    expect(result.story.events).not.toContain('第一章 雨夜')
    expect(result.story.theme).toBe('悬疑')
  })

  it('识别人名并生成人物档案与关系', () => {
    expect(result.protagonist).toBe('林晚')
    const names = result.cast.map((person) => person.name)
    expect(names).toContain('林晚')
    expect(names).toContain('陆沉')
    expect(result.cast[0].identity).toContain('主角')
    expect(result.cast[0].goal).not.toBe('')
    expect(result.relations.length).toBeGreaterThan(0)
    expect(result.relations[0].from).not.toBe(result.relations[0].to)
    expect(result.relations.some((row) => row.type === '朋友')).toBe(true)
  })

  it('分集建议补上人物、冲突与钩子', () => {
    expect(result.boardItems).toHaveLength(4)
    expect(result.boardItems.every((row) => row.goal.length > 0)).toBe(true)
    expect(result.boardItems.some((row) => row.characters.includes('林晚'))).toBe(true)
    expect(result.boardItems[0].events).toContain('雨夜')
  })

  it('无人名原文补结构占位，不再把零人物直接丢给故事门禁', () => {
    const noName = `第一章 夜班
我回到便利店，发现收银台下面多了一只旧手机。手机里只有一条没有发出的短信。

第二章 跟踪
我沿着短信里的地址找到一栋空楼，楼道尽头站着一个不肯说话的女人。老板打来电话，让我别多管。`
    const parsedNoName = splitNovelChapters(noName, 4)
    const analysis = analyzeNovel(parsedNoName.chapters, 4, { fileName: '无人名.txt' })
    expect(analysis.cast).toHaveLength(2)
    expect(analysis.cast.every((person) => person.provisional)).toBe(true)
    expect(analysis.cast.map((person) => person.name)).toEqual(['主角（待命名）', '对手（待命名）'])
    expect(analysis.relations).toHaveLength(1)
    expect(analysis.relations[0].provisional).toBe(true)
    expect(analysis.readiness.ok).toBe(true)
    expect(analysis.readiness.needsReview).toBe(true)
    expect(analysis.readiness.provisional).toBeGreaterThan(0)
    const gate = checkStoryGate({
      story: { ...analysis.story, relations: '' },
      characterCount: analysis.cast.length,
      relationCount: analysis.relations.length,
      eventCount: analysis.story.events.split('\n').filter(Boolean).length,
    })
    expect(gate.ok).toBe(true)
  })

  it('只识别到一位人物时补一位待命名对手，并保留原文主角', () => {
    const oneName = `第一章 夜班
林晚回到便利店，发现收银台下面多了一只旧手机。手机里只有一条没有发出的短信。

第二章 跟踪
林晚沿着短信里的地址找到一栋空楼，楼道尽头站着一个不肯说话的人。`
    const parsedOne = splitNovelChapters(oneName, 4)
    const analysis = analyzeNovel(parsedOne.chapters, 4, { fileName: '单人.txt' })
    expect(analysis.cast.map((person) => person.name)).toContain('林晚')
    expect(analysis.cast).toHaveLength(2)
    expect(analysis.cast[1].name).toBe('对手（待命名）')
    expect(analysis.cast[1].provisional).toBe(true)
    expect(analysis.relations).toHaveLength(1)
    expect(analysis.readiness.needsReview).toBe(true)
  })
})
