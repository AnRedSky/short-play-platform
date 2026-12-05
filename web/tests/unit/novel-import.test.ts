import { describe, expect, it } from 'vitest'
import { analyzeImport, quotedLines } from '../../src/views/workspace/create/entry'

/** 小说体样本：章节分集、引号对白、无场次标记，与《诸天英灵录》的写法一致。 */
const NOVEL = [
  '第一章 诸天的开端',
  '“师傅，野狼帮帮主奉上三千两黄金，请您攻打七玄门……”中年道士小心翼翼地说道，若是以前有这等好事，他都是抢着来的。',
  '阁楼之中传来暴躁的声音：“滚，让他滚。我不是说了，谁都不许打扰。”',
  '秦煜越发狂躁，他冷声道：“七玄门，混账的野狼帮，老子才不去当送宝童子呢。”',
  '每每想起此事，秦煜都郁闷得抓狂，一觉醒来，他竟然来到了这个陌生的世界，还成了金光上人。',
  '事后他把身上的金饰撸下来，足有十多斤重，怀疑这具身体是被金子活活坠垮的。',
  '第二天清晨，山门外的钟声响了三下。',
  '庭院里十几个弟子站成一排，谁也不敢抬头看他。',
  '秦煜走到廊下，低声道：“都散了吧，今天不见客。”',
  '弟子们退下去，院子里只剩风声。',
  '',
  '第二章 太南谷',
  '三日后，秦煜带着两个弟子进了太南谷。',
  '山谷里雾气很重，药田一眼望不到边。',
  '“这里的灵草是谁在管？”秦煜问道。',
  '“回禀师傅，是弟子在管。”一个瘦高青年答道。',
  '秦煜蹲下去捏了捏土，心里盘算着先攒一份家底。',
  '傍晚时分，谷口忽然传来马蹄声。',
  '“师傅，山下来人了。”瘦高青年急声道。',
  '秦煜抬头看了一眼天色，缓缓道：“让他们进来。”',
]

describe('小说导入的结构化识别', () => {
  it('中文引号对白能识别到说话人', () => {
    const lines = quotedLines('秦煜冷声道：“滚，让他滚。”弟子连忙退下。')
    expect(lines).toHaveLength(1)
    expect(lines[0].char).toBe('秦煜')
    expect(lines[0].text).toContain('滚')
  })

  it('引号前后的说话人都能认出来', () => {
    const before = quotedLines('秦煜低声道：“都散了吧。”')
    const after = quotedLines('“回禀师傅，是弟子在管。”一个瘦高青年答道。')
    expect(before[0].char).toBe('秦煜')
    expect(after[0].char).toBe('瘦高青年')
  })

  it('只有章节标记的小说按章切集并落到分集剧本', () => {
    const result = analyzeImport(NOVEL.join('\n'), 'story')
    expect(result.target).toBe('script')
    expect(result.label).toBe('分集剧本')
    expect(result.stats.episodes).toBe(2)
    expect(result.drafts).toHaveLength(2)
    expect(result.drafts[0].title).toBe('诸天的开端')
    expect(result.drafts[1].title).toBe('太南谷')
  })

  it('按叙事段落切场，每集至少两场且有对白', () => {
    const result = analyzeImport(NOVEL.join('\n'), 'story')
    const [first, second] = result.drafts
    expect(first.scenes.length).toBeGreaterThanOrEqual(2)
    expect(second.scenes.length).toBeGreaterThanOrEqual(2)
    const lines = result.drafts.flatMap((draft) => draft.scenes.flatMap((scene) => scene.lines))
    expect(lines.length).toBeGreaterThanOrEqual(8)
    expect(lines.some((line) => line.char === '秦煜')).toBe(true)
    expect(result.stats.lines).toBeGreaterThanOrEqual(8)
  })

  it('场景地点来自正文里的空间词，取不到时明确标未标注', () => {
    const result = analyzeImport(NOVEL.join('\n'), 'story')
    const locations = result.drafts.flatMap((draft) => draft.scenes.map((scene) => scene.location))
    expect(locations.some((name) => name === '庭院' || name === '山谷' || name === '阁楼')).toBe(true)
    expect(locations.every((name) => Boolean(name))).toBe(true)
  })
})
