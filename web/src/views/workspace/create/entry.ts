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
  characters: ImportedCharacter[]
  events: ImportedEvent[]
  /** 分析来源：模型适配器或规则兜底。 */
  source: 'model' | 'rule'
  sourceNote: string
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

/** 导入分析给出的人物条目：只保留能从正文里读到的信息，识别不到就留空待补。 */
export interface ImportedCharacter {
  name: string
  role: string
  note: string
}

/** 导入分析给出的事件条目：按集落点，后续直接进分集大纲。 */
export interface ImportedEvent {
  ep: number
  title: string
  summary: string
}

/** 导入草稿的三种落库方式：重排覆盖、并入现有集、只留方案不动正文。 */
export type ImportMode = 'replace' | 'merge' | 'plan-only'

/** 导入草稿转正文快照：动作写成动作描述，对白逐条写成人物对白，正文页签直接可读。 */
export function draftToScriptDoc(draft: ImportedDraft): string {
  const scenes = draft.scenes.map((scene, index) => {
    const prefix = `imp-${draft.no}-${index + 1}`
    return {
      id: prefix,
      no: String(index + 1).padStart(2, '0'),
      location: scene.location,
      space: '内外景',
      time: scene.time || '日',
      chars: scene.chars.split('、').map((row) => row.trim()).filter(Boolean),
      goal: draft.logline || draft.title || '',
      blocks: [
        ...(scene.action
          ? [{ id: `${prefix}-a`, type: 'action', speaker: '', tone: '', text: scene.action }]
          : []),
        ...scene.lines.map((line, lineIndex) => ({
          id: `${prefix}-l${lineIndex + 1}`,
          type: line.char === '旁白' ? 'narration' : 'dialogue',
          speaker: line.char === '旁白' ? '' : line.char,
          tone: '',
          text: line.text,
        })),
      ],
    }
  })
  return JSON.stringify({ scenes, structureConfirmed: '' })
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
  /** 导入落库方式：按方案重排、合并进现有集、仅存方案。 */
  importMode?: ImportMode
}

const TARGET_LABEL: Record<EntryAnalysis['target'], string> = {
  story: '故事创作',
  episode: '分集规划',
  script: '分集剧本',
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
  const sceneMatches = [...body.matchAll(/^\s*(?:第\s*\d+\s*场|场\s*\d+|\d+[.、]\s*(?:内景|外景)?|(?:内景|外景|INT|EXT)[.．:：\s])/gm)]
  const dialogueMatches = [...body.matchAll(/^\s*([\u4e00-\u9fa5A-Za-z0-9·]{1,10})\s*[：:]\s*(.{1,120})$/gm)]
  const quoteMatches = [...body.matchAll(/[“"][^”"]{1,200}[”"]/g)]
  const speakers = new Set(dialogueMatches.map((item) => item[1].trim()))
  /** 小说没有集次标记时按章节切集，章节就是长篇最稳定的分集单位。 */
  const episodeMarkers = episodeMatches.length ? episodeMatches : chapterMatches
  const markerKind: 'episode' | 'chapter' = episodeMatches.length ? 'episode' : 'chapter'
  const episodes = episodeMarkers.length
  const paragraphCount = paragraphsOf(body).length
  /** 没有场次标记但段落足够多时，按每四段一场估算，长篇才能被判成剧本而不是故事。 */
  const estimatedScenes = paragraphCount >= 6 ? Math.min(8, Math.ceil(paragraphCount / 4)) : 0
  const scenes = sceneMatches.length || estimatedScenes
  const lines = dialogueMatches.length + quoteMatches.length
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
  const drafts = level === 'story' ? [] : parseDrafts(body, episodeMarkers, level, markerKind)
  /** 说话人按最终草稿里的对白统计，引号对白里认出来的名字也算，避免“0 个说话人”和识别人物打架。 */
  const draftSpeakers = new Set(
    drafts.flatMap((draft) =>
      draft.scenes.flatMap((scene) => scene.lines.map((line) => line.char).filter((name) => name && name !== '旁白')),
    ),
  )
  const speakerCount = draftSpeakers.size || speakers.size
  const evidence = [
    `正文 ${chars.toLocaleString('zh-CN')} 字`,
    episodes
      ? markerKind === 'episode'
        ? `识别 ${episodes} 个集次标记`
        : `识别 ${episodes} 个章节标记，按章切集`
      : '未识别到集次标记',
    scenes ? `识别 ${scenes} 个场次${sceneMatches.length ? '标记' : '（按叙事段落估算）'}` : '未识别到场次标记',
    lines
      ? `识别 ${lines} 条人物对白 · ${speakerCount} 个说话人${
          quoteMatches.length ? `（其中 ${quoteMatches.length} 条引号对白）` : ''
        }`
      : '未识别到人物对白',
    chapters ? `识别 ${chapters} 个章节标记` : '未识别到章节标记',
  ]
  const characters = extractCharacters(dialogueMatches, body)
  const events = buildEvents(body, drafts)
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
    stats: { chars, episodes: episodes || 1, scenes, lines, characters: speakerCount, chapters },
    drafts,
    characters,
    events,
    source: 'rule',
    sourceNote: '规则分析：按集次、场次与对白标记提取，未接入导入模型时使用',
  }
}

function extractCharacters(matches: RegExpMatchArray[], body = ''): ImportedCharacter[] {
  const counts = new Map<string, number>()
  for (const match of matches) {
    const name = match[1]?.trim()
    if (!name || name === '旁白') continue
    counts.set(name, (counts.get(name) ?? 0) + 1)
  }
  /** 小说对白只有引号，说话人藏在引号前后的叙述里，这里一并统计，人物条目才不会是空的。 */
  for (const line of quotedLines(body.slice(0, 40000))) {
    if (!line.char || line.char === '旁白') continue
    counts.set(line.char, (counts.get(line.char) ?? 0) + 1)
  }
  return [...counts.entries()]
    .sort((left, right) => right[1] - left[1])
    .slice(0, 12)
    .map(([name, count]) => ({
      name,
      role: count >= 3 ? '主要说话人' : '次要说话人',
      note: `导入正文中 ${count} 段对白，身份与外形待补`,
    }))
}

function buildEvents(body: string, drafts: ImportedDraft[]): ImportedEvent[] {
  if (drafts.length) {
    return drafts.slice(0, 24).map((draft) => ({
      ep: draft.no,
      title: draft.title || `第 ${draft.no} 集`,
      summary: draft.logline || draft.scenes[0]?.action || '本集事件待补',
    }))
  }
  const head = body.split(/\n{2,}/).map((row) => row.trim()).filter(Boolean).slice(0, 6)
  return head.map((row, index) => ({
    ep: index + 1,
    title: `导入事件 ${index + 1}`,
    summary: firstSentence(row).slice(0, 90),
  }))
}

function parseDrafts(
  body: string,
  markers: RegExpMatchArray[],
  level: EntryAnalysis['level'],
  kind: 'episode' | 'chapter' = 'episode',
): ImportedDraft[] {
  const episodeSegments = splitByMatches(body, markers, kind)
  const total = level === 'script' ? episodeSegments.length : 1
  return Array.from({ length: Math.max(1, total) }, (_, index) => {
    const segment = episodeSegments[index] ?? { title: '', text: body }
    const scenes = buildScenes(segment.text, index, segment.title)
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
      : header.replace(/^第\s*[0-9一二三四五六七八九十百]+\s*[章回节]\s*[：:]?/, '').trim() || `第 ${index + 1} 集`
    return { title, text: body.slice(start, end).trim() }
  })
}

/** 段落切分：优先按空行，只有单换行时按行切；小说排版两种都有。 */
function paragraphsOf(text: string): string[] {
  const blocks = text.split(/\n{2,}/).map((row) => row.trim()).filter(Boolean)
  if (blocks.length >= 3) return blocks
  const lines = text.split('\n').map((row) => row.trim()).filter(Boolean)
  return lines.length > blocks.length ? lines : blocks
}

/** 常见空间词：小说很少有场次标题，只能靠这些词判断“换地方了”。 */
const LOCATION_WORDS = [
  '阁楼', '庭院', '山门', '大殿', '山谷', '街头', '街市', '酒楼', '客栈', '书房', '屋内', '屋外',
  '林间', '密室', '广场', '码头', '城门', '巷口', '洞府', '药园', '演武场', '集市', '山顶', '河边',
  '廊下', '船舱', '马车', '厢房', '偏殿', '后山', '灵田', '牢房',
]
/** 时间跳转词：出现即视为可以另起一场，短剧一场不宜跨昼夜。 */
const TURN_CUES = /^(?:次日|翌日|三日后|数日后|半个时辰后|与此同时|另一边|夜里|深夜|清晨|傍晚|天亮|入夜)/

/** 从引号前后的叙述里找说话人：优先“名字＋说/道”紧贴引号的一侧，找不到按旁白处理。 */
function guessSpeaker(fragment: string): string {
  if (!fragment) return ''
  const verbs = ['低声道', '沉声道', '冷声道', '说道', '问道', '答道', '笑道', '喊道', '开口', '回话', '喃喃', '说', '道', '问', '答', '喊', '叹']
  for (const verb of verbs) {
    const at = fragment.lastIndexOf(verb)
    if (at <= 0) continue
    const name = candidateName(fragment.slice(0, at))
    if (name) return name
  }
  return ''
}

/** 叙述里的主语常带定语与副词，先截到最后一个标点之后再取短名，避免把“心翼翼的”当成人物。 */
function candidateName(segment: string): string {
  let text = segment.replace(/^.*[，。！？；：、\n“”"'（）()\s]/, '')
  text = text.replace(/^(一个|一名|一位|那个|这个|这人|那人|只见|那|这)/, '')
  text = text.replace(/([的地得了着儿])+$/, '')
  /** 名字后面常紧跟状语，先剥掉再截长，否则“小和尚激动的”会被截成“小和尚激”。 */
  const adverbs = ['小心翼翼', '淡淡', '微微', '冷冷', '慢慢', '缓缓', '轻轻', '激动', '显然', '竟然', '忽然', '猛地', '顿时', '连忙', '轻声', '低声', '冷声', '沉声']
  let stripped = true
  while (stripped) {
    stripped = false
    for (const adverb of adverbs) {
      if (text.endsWith(adverb) && text.length > adverb.length) {
        text = text.slice(0, -adverb.length)
        stripped = true
      }
    }
  }
  if (text.length > 4) text = text.slice(0, 4)
  if (text.length >= 2 && /[显居竟正也都便就又却还在不没忽猛顿忙微看想知说问答道喊叹的]$/.test(text)) {
    text = text.slice(0, -1)
  }
  return /^[\u4e00-\u9fa5]{2,4}$/.test(text) ? text : ''
}

/** 解析中文引号对白：小说与散文都靠这一层才能变成可拍的对白行。 */
export function quotedLines(text: string): ImportedLine[] {
  const out: ImportedLine[] = []
  const regex = /[“"]([^”"\n]{1,200})[”"]/g
  let match: RegExpExecArray | null
  while ((match = regex.exec(text))) {
    const before = text.slice(Math.max(0, match.index - 26), match.index)
    const after = text.slice(match.index + match[0].length, match.index + match[0].length + 20)
    const speaker = guessSpeaker(before) || guessSpeaker(after) || '旁白'
    const line = match[1].replace(/\s+/g, ' ').trim()
    if (line) out.push({ char: speaker, text: line })
    if (out.length >= 120) break
  }
  return out
}

function detectLocation(text: string): string {
  return LOCATION_WORDS.find((word) => text.includes(word)) ?? ''
}

/** 按叙事段落切场：满四段、换地点或出现时间跳转就另起一场，长篇小说才不会只剩一场。 */
function narrativeChunks(text: string): string[] {
  const paragraphs = paragraphsOf(text)
  if (paragraphs.length < 2) return text.trim() ? [text.trim()] : []
  const chunks: string[] = []
  let current: string[] = []
  let location = ''
  for (const paragraph of paragraphs) {
    const nextLocation = detectLocation(paragraph)
    const shouldBreak =
      current.length >= 4 ||
      (current.length >= 2 && ((nextLocation && location && nextLocation !== location) || TURN_CUES.test(paragraph)))
    if (shouldBreak) {
      chunks.push(current.join('\n\n'))
      current = []
      location = ''
      if (chunks.length >= 8) break
    }
    current.push(paragraph)
    if (!location && nextLocation) location = nextLocation
  }
  if (current.length && chunks.length < 8) chunks.push(current.join('\n\n'))
  return chunks
}

function buildScenes(
  text: string,
  episodeIndex: number,
  episodeTitle = '',
): ImportedScene[] {
  const sceneChunks = splitScenes(text)
  const chunks = sceneChunks.length >= 2 ? sceneChunks.slice(0, 8) : narrativeChunks(text).slice(0, 8)
  if (!chunks.length) chunks.push(text || `第 ${episodeIndex + 1} 集正文待补`)

  return chunks.map((chunk, index) => {
    /** 章节标题不是画面内容，先摘掉，否则第一场的动作会从“第一章”开始。 */
    const sceneText = chunk.replace(/^\s*第\s*[0-9一二三四五六七八九十百]+\s*[章回节集][^\n]*\n?/, '').trim() || chunk
    const header = sceneText.split('\n').find((line) => /内景|外景|INT|EXT|场/.test(line)) ?? ''
    const colonLines = [...chunk.matchAll(/^\s*([\u4e00-\u9fa5A-Za-z0-9·]{1,10})\s*[：:]\s*(.{1,120})$/gm)]
      .map((match) => ({ char: match[1].trim(), text: match[2].trim() }))
      .slice(0, 12)
    const lines = colonLines.length ? colonLines : quotedLines(sceneText).slice(0, 12)
    const names = new Set(lines.map((line) => line.char).filter((name) => name && name !== '旁白'))
    const action = sceneText
      .split('\n')
      .filter((line) => line.trim() && !/^\s*[\u4e00-\u9fa5A-Za-z0-9·]{1,10}\s*[：:]/.test(line))
      .slice(0, 3)
      .join(' ')
      .replace(/[“"][^”"]{1,200}[”"]/g, '')
      .replace(/^.*?(?:内景|外景|INT|EXT)[^\n]*/, '')
      .replace(/\s+/g, ' ')
      .trim()
    const location = header.match(/(?:内景|外景)[\s·:：-]*([^·\n]+)/)?.[1]?.trim() || detectLocation(sceneText) || '未标注场景'
    return {
      no: `${episodeIndex + 1}-${index + 1}`,
      location,
      time: header.match(/(日|夜|晨|昏|清晨|傍晚|深夜)/)?.[1] ?? (TURN_CUES.test(sceneText) ? '夜' : '日'),
      chars: [...names].slice(0, 5).join('、') || (lines.length ? '旁白' : '待补人物'),
      action: action.slice(0, 120) || `${episodeTitle || `第 ${episodeIndex + 1} 集`}第 ${index + 1} 场：人物进入场景，冲突开始。`,
      lines: lines.length ? lines : [{ char: '旁白', text: action.slice(0, 90) || '待补台词' }],
    }
  })
}

function splitScenes(text: string): string[] {
  const cleaned = text.replace(/\r\n?/g, '\n')
  const positions: number[] = []
  const regex = /^\s*(?:第\s*\d+\s*场|场\s*\d+|\d+[.、]\s*(?:内景|外景)?|(?:内景|外景|INT|EXT)[.．:：\s])/gm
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
