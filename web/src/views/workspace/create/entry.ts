/** 创作入口：一句话创意成稿、故事方向到方案、导入内容完整度分析与文档正文提取。 */

export interface EntryAnalysis {
  level: 'story' | 'episode' | 'script'
  target: 'story' | 'episode' | 'script'
  score: number
  label: string
  summary: string
  excerpt: string
  evidence: string[]
  stats: {
    chars: number
    episodes: number
    scenes: number
    lines: number
    characters: number
    chapters: number
  }
  drafts: ImportedDraft[]
}

export interface ImportedLine {
  char: string
  text: string
}

export interface ImportedScene {
  no: string
  location: string
  time: string
  chars: string
  action: string
  lines: ImportedLine[]
}

export interface ImportedDraft {
  no: number
  title: string
  logline: string
  hook: string
  scenes: ImportedScene[]
}

export interface IdeaProposal {
  title: string
  premise: string
  selling: string
  theme: string
  hook: string
  summary: string
  source: string
}

export interface EntryStoryPlan {
  background: string
  mainline: string
  conflict: string
  ending: string
}

/** 入口提交的统一载荷：按阶段执行写简报、生成方向、确认方案或进入工作区。 */
export interface EntrySubmitPayload {
  action: 'generate-directions' | 'select-direction' | 'apply-idea' | 'apply-import'
  entry: 'idea' | 'import'
  choice: 'spark' | 'preference' | 'story' | 'script'
  text: string
  fileName?: string
  fileSize?: number
  proposal?: IdeaProposal
  analysis?: EntryAnalysis
  planId?: string
  storyPlan?: EntryStoryPlan
}

const TARGET_LABEL: Record<EntryAnalysis['target'], string> = {
  story: '故事创作',
  episode: '分集规划',
  script: '分集剧本',
}

const CN_NUMBER: Record<string, number> = {
  一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10,
}

function toNumber(value: string): number {
  if (/^\d+$/.test(value)) return Number(value)
  if (value === '十一') return 11
  if (value === '十二') return 12
  const tens = value.match(/^十([一二三四五六七八九])$/)
  if (tens) return 10 + CN_NUMBER[tens[1]]
  const mixed = value.match(/^([一二三四五六七八九])十([一二三四五六七八九]?)$/)
  if (mixed) return CN_NUMBER[mixed[1]] * 10 + (mixed[2] ? CN_NUMBER[mixed[2]] : 0)
  return CN_NUMBER[value] ?? 0
}

function compact(text: string): string {
  return text.replace(/\r\n?/g, '\n').replace(/[ \t\u3000]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim()
}

function firstSentence(text: string): string {
  const clean = text.replace(/\s+/g, ' ').trim()
  const found = clean.match(/^(.{4,80}?[。！？!?；;])/)
  return found ? found[1] : clean.slice(0, 80)
}

export function buildIdeaProposal(input: string, preference: boolean): IdeaProposal {
  const text = input.replace(/\s+/g, ' ').trim()
  const quoted = text.match(/《([^》]{2,24})》/)
  const clause = text.split(/[，。；：！？,;:!?]/).find((item) => item.trim().length >= 4)?.trim() ?? text.slice(0, 16)
  const title = quoted?.[1] ?? clause.slice(0, 16)
  const genre = /悬疑|推理/.test(text) ? '悬疑' : /甜宠|爱情|情感/.test(text) ? '情感' : /古装|权谋/.test(text) ? '古装' : '都市'
  const premise = preference
    ? `按「${text.slice(0, 60)}」的偏好，故事从一个被日常掩盖的异常开始：主角必须在一件看似普通的事里，做出会改变关系的选择。`
    : text
  const hookSource = firstSentence(text)
  return {
    title: title || '未命名故事',
    premise,
    selling: `${genre}底色 + 一个强钩子 + 每集一次关系变化；让观众先追问原因，再关心人物选择。`,
    theme: '人在失去掌控时，如何面对自己真正想要的关系与生活。',
    hook: `${hookSource.replace(/[。！？!?]$/, '')}；前三秒先给反常结果，再倒回原因。`,
    summary: `《${title || '未命名故事'}》：${premise}`,
    source: preference ? '按创作偏好构思' : '一句话灵感扩写',
  }
}

/** 方向确认后生成故事方案四字段，可直接写回故事方案视图。 */
export function buildStoryPlan(proposal: IdeaProposal, direction?: Record<string, unknown>): EntryStoryPlan {
  const selling = String(direction?.selling ?? proposal.selling)
  const theme = String(direction?.theme ?? proposal.theme)
  const hook = String(direction?.hook ?? proposal.hook)
  return {
    background: `围绕「${proposal.premise}」展开：故事发生在日常可识别的城市空间，楼道、信件、雨夜等重复意象构成统一影像基调。`,
    mainline: `主角为了查清「${proposal.title}」背后的真相，先拿到一个阶段答案，再被对手夺走主动权；${selling}贯穿全剧，每两到三集完成一次关系变化。`,
    conflict: `主角要真相与改变，对手要稳定与掩盖；核心主题是「${theme}」。每次靠近答案，都会伤害一个仍想保护的人。`,
    ending: `最后一集回扣开场：${hook}主角得到答案却不报复，把选择权交回给对手，关系完成不可逆的收束。`,
  }
}

/** 导入故事或剧本时，按已识别内容生成改编方案，保留原有集场结构作为骨架。 */
export function buildImportedStoryPlan(analysis: EntryAnalysis, fileName = '导入内容'): EntryStoryPlan {
  return {
    background: `从「${fileName}」改编：保留 ${analysis.stats.episodes} 集、${analysis.stats.scenes} 个场次与 ${analysis.stats.lines} 条对白形成的原有骨架；未识别部分按短剧节奏补齐。`,
    mainline: `${analysis.excerpt}主线沿已有事件推进，每集先给一个阶段结果，再留一个未解释动作接下一集。`,
    conflict: '主角要查清真相并改变现状，对手要维持已有秩序；双方都握有一部分事实，谁先摊牌谁先失去筹码。',
    ending: '结尾回扣导入内容里最早出现的异常细节，把未回答的问题收束到一个明确选择，同时给下游制作留下可执行的分场。',
  }
}
export function analyzeImport(text: string, kind: 'story' | 'script'): EntryAnalysis {
  const body = compact(text)
  const chars = body.replace(/\s/g, '').length
  const episodePattern = /第\s*([0-9一二三四五六七八九十百]+)\s*集/g
  const episodeMatches = [...body.matchAll(episodePattern)]
  const chapterMatches = [...body.matchAll(/第\s*([0-9一二三四五六七八九十百]+)\s*[章回节]|序章|楔子/g)]
  const sceneMatches = [...body.matchAll(/^\s*(?:第\s*\d+\s*场|场\s*\d+|\d+[\.、]\s*(?:内景|外景)?|(?:内景|外景|INT|EXT)[\.．:：\s])/gm)]
  const dialogueMatches = [...body.matchAll(/^\s*([\u4e00-\u9fa5A-Za-z0-9·]{1,10})\s*[：:]\s*(.{1,120})$/gm)]
  const speakers = new Set(dialogueMatches.map((item) => item[1].trim()))
  const episodes = episodeMatches.length
  const scenes = sceneMatches.length
  const lines = dialogueMatches.length
  const chapters = chapterMatches.length

  let score = 24
  if (chars >= 300) score += 8
  if (chars >= 800) score += 10
  if (chars >= 2000) score += 8
  if (chars >= 6000) score += 6
  if (chapters >= 2) score += 6
  if (episodes >= 2) score += 12
  if (scenes >= 2) score += 10
  if (lines >= 6) score += 10
  if (speakers.size >= 2) score += 6
  score = Math.min(98, score)

  const level: EntryAnalysis['level'] =
    episodes >= 2 && scenes >= 3 && lines >= 8
      ? 'script'
      : episodes >= 2 || scenes >= 3
        ? 'episode'
        : 'story'
  const target = level
  const evidence = [
    `正文 ${chars.toLocaleString('zh-CN')} 字`,
    episodes ? `识别 ${episodes} 个集次标记` : '未识别到集次标记',
    scenes ? `识别 ${scenes} 个场次标记` : '未识别到场次标记',
    lines ? `识别 ${lines} 条人物对白 · ${speakers.size} 个说话人` : '未识别到人物对白',
    chapters ? `识别 ${chapters} 个章节标记` : '未识别到章节标记',
  ]

  const drafts = level === 'story' ? [] : parseDrafts(body, episodeMatches, level)
  const excerpt = body.slice(0, 180).replace(/\n/g, ' ')
  const summary = kind === 'script'
    ? `导入剧本：${chars.toLocaleString('zh-CN')} 字，${episodes || 1} 集，${scenes} 场，${lines} 条对白。`
    : `导入故事：${chars.toLocaleString('zh-CN')} 字，${chapters} 个章节标记，${episodes} 个集次标记。`

  return {
    level,
    target,
    score,
    label: TARGET_LABEL[target],
    summary,
    excerpt,
    evidence,
    stats: { chars, episodes: episodes || 1, scenes, lines, characters: speakers.size, chapters },
    drafts,
  }
}

function parseDrafts(
  body: string,
  episodeMatches: RegExpMatchArray[],
  level: EntryAnalysis['level'],
): ImportedDraft[] {
  const episodeSegments = splitByMatches(body, episodeMatches, 'episode')
  const total = level === 'script' ? episodeSegments.length : 1
  return Array.from({ length: Math.max(1, total) }, (_, index) => {
    const segment = episodeSegments[index] ?? { title: '', text: body }
    const scenes = buildScenes(segment.text, index)
    const firstAction = scenes.find((scene) => scene.action)?.action ?? segment.text.replace(/\s+/g, ' ').trim()
    return {
      no: index + 1,
      title: segment.title || `第 ${index + 1} 集`,
      logline: firstSentence(firstAction).slice(0, 80),
      hook: scenes.at(-1)?.lines[0]?.text.slice(0, 60) || '结尾留一个未解动作，接下一集。',
      scenes,
    }
  })
}

function splitByMatches(
  body: string,
  matches: RegExpMatchArray[],
  kind: 'episode' | 'chapter',
): Array<{ title: string; text: string }> {
  if (!matches.length) return [{ title: '', text: body }]
  return matches.map((match, index) => {
    const start = match.index ?? 0
    const end = matches[index + 1]?.index ?? body.length
    const headEnd = body.indexOf('\n', start)
    const header = body.slice(start, headEnd === -1 ? start + 40 : headEnd).trim()
    const title = kind === 'episode'
      ? header.replace(/^第\s*[0-9一二三四五六七八九十百]+\s*集\s*[：:]?/, '').trim()
      : header
    return { title, text: body.slice(start, end).trim() }
  })
}

function buildScenes(
  text: string,
  episodeIndex: number,
): ImportedScene[] {
  const sceneChunks = splitScenes(text)
  const chunks = sceneChunks.length >= 2
    ? sceneChunks.slice(0, 8)
    : text.split(/\n{2,}/).map((item) => item.trim()).filter(Boolean).slice(0, 3)
  if (!chunks.length) chunks.push(text || `第 ${episodeIndex + 1} 集正文待补`)

  return chunks.map((chunk, index) => {
    const header = chunk.split('\n').find((line) => /内景|外景|INT|EXT|场/.test(line)) ?? ''
    const dialogLines = [...chunk.matchAll(/^\s*([\u4e00-\u9fa5A-Za-z0-9·]{1,10})\s*[：:]\s*(.{1,120})$/gm)]
      .map((match) => ({ char: match[1].trim(), text: match[2].trim() }))
      .slice(0, 12)
    const names = new Set(dialogLines.map((line) => line.char))
    const action = chunk
      .split('\n')
      .filter((line) => line.trim() && !/^\s*[\u4e00-\u9fa5A-Za-z0-9·]{1,10}\s*[：:]/.test(line))
      .slice(0, 4)
      .join(' ')
      .replace(/^.*?(?:内景|外景|INT|EXT)[^\n]*/, '')
      .trim()
    return {
      no: `${episodeIndex + 1}-${index + 1}`,
      location: header.match(/(?:内景|外景)[\s·:：-]*([^·\n]+)/)?.[1]?.trim() || '未标注场景',
      time: header.match(/(日|夜|晨|昏|清晨|傍晚|深夜)/)?.[1] ?? '日',
      chars: [...names].slice(0, 5).join('、') || '待补人物',
      action: action.slice(0, 120) || '人物进入场景，冲突开始。',
      lines: dialogLines.length ? dialogLines : [{ char: '旁白', text: action.slice(0, 90) || '待补台词' }],
    }
  })
}

function splitScenes(text: string): string[] {
  const cleaned = text.replace(/\r\n?/g, '\n')
  const positions: number[] = []
  const regex = /^\s*(?:第\s*\d+\s*场|场\s*\d+|\d+[\.、]\s*(?:内景|外景)?|(?:内景|外景|INT|EXT)[\.．:：\s])/gm
  let match: RegExpExecArray | null
  while ((match = regex.exec(cleaned))) positions.push(match.index)
  if (positions.length < 2) return [cleaned.trim()]
  return positions.map((start, index) => cleaned.slice(start, positions[index + 1] ?? cleaned.length).trim()).filter(Boolean)
}

/** 从上传文件提取正文：文本直接读取，文档与 PDF 走浏览器端解析。 */
export async function documentTextFromFile(file: File): Promise<string> {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (['txt', 'md', 'markdown', 'fountain'].includes(ext)) return file.text()
  if (ext === 'docx') {
    const mammoth = await import('mammoth')
    const result = await mammoth.extractRawText({ arrayBuffer: await file.arrayBuffer() })
    return result.value
  }
  if (ext === 'pdf') {
    const pdfjs = await import('pdfjs-dist/legacy/build/pdf.mjs')
    const workerUrl = (await import('pdfjs-dist/legacy/build/pdf.worker.min.mjs?url')).default
    pdfjs.GlobalWorkerOptions.workerSrc = workerUrl
    const doc = await pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) }).promise
    const pages = Math.min(doc.numPages, 60)
    const parts: string[] = []
    for (let no = 1; no <= pages; no += 1) {
      const page = await doc.getPage(no)
      const content = await page.getTextContent()
      parts.push(content.items.map((item) => ('str' in item ? item.str : '')).join(' '))
    }
    return parts.join('\n\n')
  }
  return file.text()
}
