import { describe, expect, it } from 'vitest'
import {
  buildImportMeta,
  buildSynopsis,
  decodeNovelText,
  planEpisodesFromChapters,
  splitNovelChapters,
  NovelImportError,
} from '../../src/views/workspace/create/domain/novel-import'

const CN_NOVEL = `序言部分，先交代旧城与那场雨。

第一章 雨夜
林晚回到旧城，站台上没有人接她。她攥着一封退回来的信。

第二章 旧信
信里只有一句话：别去找那栋楼。她还是去了。

第三章 空楼
楼里没有灯，只有一间办公室还亮着。
`

describe('小说章节识别', () => {
  it('识别中文章回标题，并把序言并成序章', () => {
    const result = splitNovelChapters(CN_NOVEL, 10)
    expect(result.mode).toBe('chapters')
    expect(result.chapters.map((chapter) => chapter.title)).toEqual([
      '序章',
      '第一章 雨夜',
      '第二章 旧信',
      '第三章 空楼',
    ])
    expect(result.chapters[1].chars).toBeGreaterThan(10)
  })

  it('识别 Markdown 标题与英文章节', () => {
    const text = `# 第一章 开端\n内容一。\n\n## 第二章 转折\n内容二。\n\nChapter 3 结局\n内容三。`
    const result = splitNovelChapters(text, 6)
    expect(result.chapters).toHaveLength(3)
    expect(result.chapters[2].title).toContain('Chapter 3')
  })

  it('没有章节标记时按段落与目标集数均分', () => {
    const text = ['第一段内容。', '第二段内容。', '第三段内容。', '第四段内容。'].join('\n\n')
    const result = splitNovelChapters(text, 2)
    expect(result.mode).toBe('even')
    expect(result.chapters).toHaveLength(2)
  })

  it('空内容直接报错', () => {
    expect(() => splitNovelChapters('   ', 4)).toThrow(NovelImportError)
  })
})

describe('章节映射分集', () => {
  const chapters = Array.from({ length: 10 }, (_, index) => ({
    no: index + 1,
    title: `第 ${index + 1} 章`,
    body: `第 ${index + 1} 章的正文内容，用来生成分集摘要。`,
    chars: 30,
  }))

  it('章节多于目标集数时按顺序分组', () => {
    const rows = planEpisodesFromChapters(chapters, 4)
    expect(rows).toHaveLength(4)
    expect(rows[0].sourceNos.length).toBeGreaterThan(1)
    expect(rows[3].no).toBe(4)
    expect(rows.every((row) => row.status === '待规划')).toBe(true)
  })

  it('章节少于目标集数时一章一集，剩余留待规划', () => {
    const rows = planEpisodesFromChapters(chapters.slice(0, 3), 8)
    expect(rows).toHaveLength(3)
  })
})

describe('导入来源与梗概', () => {
  it('来源信息只保留章节摘要，不保存全文', () => {
    const parsed = splitNovelChapters(CN_NOVEL, 4)
    const meta = buildImportMeta('novel.txt', 'txt', parsed)
    expect(meta.chapterCount).toBe(4)
    expect(meta.chapters.every((chapter) => !('body' in chapter))).toBe(true)
    expect(meta.chapters[0].excerpt.length).toBeLessThanOrEqual(101)
  })

  it('梗概不超过上限', () => {
    const parsed = splitNovelChapters(CN_NOVEL, 4)
    expect(buildSynopsis(parsed.chapters, 40).length).toBeLessThanOrEqual(41)
  })

  it('UTF-8 文本解码后去掉字节序标记', () => {
    const buffer = new TextEncoder().encode('\uFEFF第一章 起点\n正文').buffer
    expect(decodeNovelText(buffer).startsWith('第一章')).toBe(true)
  })
})
