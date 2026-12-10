/**
 * 小说改编导入：读文本、认章节、按目标集数生成分集建议。
 *
 * 只支持纯文本与 Markdown，不引入 Word/PDF 解析依赖；不调用模型，章节识别与拆集都是确定性规则，
 * 生成结果落进分集规划后仍可逐集改。全文不写入工作区快照，只保留章节标题、字数与摘要。
 */

import { stageFor, type EpisodePlanItem } from './episode-plan'

export const MAX_FILE_BYTES = 5 * 1024 * 1024
export const MAX_CHAPTERS = 500
export const MAX_SYNOPSIS = 2000

export type ChapterMode = 'chapters' | 'even'

export interface NovelChapter {
  no: number
  title: string
  body: string
  chars: number
}

export interface NovelParseResult {
  mode: ChapterMode
  chapters: NovelChapter[]
  charCount: number
}

export interface NovelImportMeta {
  fileName: string
  fileType: string
  charCount: number
  chapterCount: number
  chapters: Array<{ no: number; title: string; chars: number; excerpt: string }>
  importedAt: string
}

export class NovelImportError extends Error {
  code: 'empty' | 'too-large' | 'unsupported' | 'encoding' | 'too-many-chapters'

  constructor(code: NovelImportError['code'], message: string) {
    super(message)
    this.code = code
    this.name = 'NovelImportError'
  }
}

const HEADING =
  /^\s*(?:#{1,3}\s+(.+?)|(第[0-9零〇一二三四五六七八九十百千万两]+[章节回卷部篇](?:[\s·：:、.-]{0,3}.{0,40})?)|((?:Chapter|chapter|CHAPTER)\s+\d{1,4}(?:[.:：\s-].{0,40})?))\s*$/

export function decodeNovelText(buffer: ArrayBuffer): string {
  let text = ''
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(buffer)
  } catch {
    try {
      text = new TextDecoder('gb18030').decode(buffer)
    } catch {
      throw new NovelImportError('encoding', '文件编码无法识别，请另存为 UTF-8 文本后再导入')
    }
  }
  return text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')
}

export async function readNovelFile(file: File): Promise<{ name: string; type: string; text: string }> {
  const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!['txt', 'md', 'markdown', 'text'].includes(extension)) {
    throw new NovelImportError('unsupported', '只支持 txt 与 md 文本文件；Word、PDF 请先另存为文本')
  }
  if (file.size > MAX_FILE_BYTES) {
    throw new NovelImportError('too-large', '文件超过 5 兆字节，请拆分后再导入')
  }
  const buffer = await file.arrayBuffer()
  const text = decodeNovelText(buffer)
  if (!text.trim()) throw new NovelImportError('empty', '文件是空的，没有可导入的文字')
  return { name: file.name, type: extension, text }
}

function headingTitle(line: string): string {
  const match = line.match(HEADING)
  if (!match) return ''
  return String(match[1] ?? match[2] ?? match[3] ?? '')
    .replace(/^#+\s*/, '')
    .trim()
}

function makeChapter(no: number, title: string, body: string): NovelChapter {
  const text = body.trim()
  return { no, title: title.trim() || `第 ${no} 章`, body: text, chars: text.length }
}

/** 无章节标记时按段落均分：先把空行分段，再按目标集数装箱；没有目标就按每段一章。 */
function splitEvenly(text: string, targetEpisodes: number): NovelChapter[] {
  const paragraphs = text
    .split(/\n{2,}/)
    .map((part) => part.trim())
    .filter(Boolean)
  const pieces = paragraphs.length ? paragraphs : [text.trim()]
  const buckets = Math.max(1, Math.min(targetEpisodes || pieces.length, pieces.length, MAX_CHAPTERS))
  const chapters: NovelChapter[] = []
  const perBucket = Math.ceil(pieces.length / buckets)
  for (let index = 0; index < buckets; index += 1) {
    const body = pieces.slice(index * perBucket, (index + 1) * perBucket).join('\n\n').trim()
    if (!body) continue
    chapters.push(makeChapter(chapters.length + 1, `第 ${chapters.length + 1} 章`, body))
  }
  return chapters
}

export function splitNovelChapters(text: string, targetEpisodes = 0): NovelParseResult {
  const source = String(text ?? '').replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')
  if (!source.trim()) throw new NovelImportError('empty', '内容为空，没有可识别的章节')

  const lines = source.split('\n')
  const chapters: NovelChapter[] = []
  let title = ''
  let buffer: string[] = []
  const preface: string[] = []

  const flush = () => {
    const body = buffer.join('\n').trim()
    if (title || body) chapters.push(makeChapter(chapters.length + 1, title, body))
    buffer = []
    title = ''
  }

  for (const line of lines) {
    const found = headingTitle(line)
    if (found) {
      flush()
      title = found
      continue
    }
    if (chapters.length === 0 && !title) preface.push(line)
    else buffer.push(line)
  }
  flush()

  const prefaceText = preface.join('\n').trim()
  if (prefaceText.length >= 10) {
    chapters.unshift(makeChapter(1, '序章', prefaceText))
    chapters.forEach((chapter, index) => {
      chapter.no = index + 1
    })
  }

  const mode: ChapterMode = chapters.length >= 2 ? 'chapters' : 'even'
  const result = mode === 'chapters' ? chapters : splitEvenly(source, targetEpisodes)
  if (!result.length) throw new NovelImportError('empty', '没有识别到可导入的正文')
  if (result.length > MAX_CHAPTERS) {
    throw new NovelImportError('too-many-chapters', `识别到 ${result.length} 章，超过五百章上限，请拆分后再导入`)
  }
  return { mode, chapters: result, charCount: source.trim().length }
}

export function summarize(text: string, limit = 120): string {
  const clean = String(text ?? '')
    .replace(/\s+/g, ' ')
    .trim()
  return clean.length > limit ? `${clean.slice(0, limit)}…` : clean
}

/**
 * 章节映射为分集：章节不少于目标集数时按顺序分组，少于目标时一章一集，剩余集留待规划。
 * 只取章节标题与摘要，不把全文塞进集纲。
 */
export function groupChaptersForEpisodes(chapters: NovelChapter[], targetEpisodes: number): NovelChapter[][] {
  if (!chapters.length) return []
  const target = Math.max(1, Math.trunc(Number(targetEpisodes) || chapters.length))
  const groups: NovelChapter[][] = []
  if (chapters.length >= target) {
    for (let index = 0; index < target; index += 1) {
      const start = Math.floor((index * chapters.length) / target)
      const end = Math.max(start + 1, Math.floor(((index + 1) * chapters.length) / target))
      groups.push(chapters.slice(start, end))
    }
  } else {
    groups.push(...chapters.map((chapter) => [chapter]))
  }
  return groups
}

export function planEpisodesFromChapters(chapters: NovelChapter[], targetEpisodes: number): EpisodePlanItem[] {
  const groups = groupChaptersForEpisodes(chapters, targetEpisodes)
  const target = Math.max(1, Math.trunc(Number(targetEpisodes) || chapters.length))
  return groups.map((group, index) => {
    const no = index + 1
    const first = group[0]
    return {
      no,
      sourceNos: group.map((chapter) => chapter.no),
      stage: stageFor(no, target).label,
      title: first.title,
      goal: summarize(first.body, 100),
      conflict: '',
      events: group.map((chapter) => chapter.title).join('；'),
      characters: '',
      development: '',
      result: '',
      hook: '',
      status: '待规划',
    }
  })
}

export function buildImportMeta(
  fileName: string,
  fileType: string,
  parsed: NovelParseResult,
): NovelImportMeta {
  return {
    fileName,
    fileType,
    charCount: parsed.charCount,
    chapterCount: parsed.chapters.length,
    chapters: parsed.chapters.map((chapter) => ({
      no: chapter.no,
      title: chapter.title,
      chars: chapter.chars,
      excerpt: summarize(chapter.body, 100),
    })),
    importedAt: new Date().toISOString(),
  }
}

export function buildSynopsis(chapters: NovelChapter[], maxLength = MAX_SYNOPSIS): string {
  const text = chapters
    .map((chapter) => `${chapter.title}\n${summarize(chapter.body, 160)}`)
    .join('\n\n')
  return text.length > maxLength ? `${text.slice(0, maxLength)}…` : text
}
