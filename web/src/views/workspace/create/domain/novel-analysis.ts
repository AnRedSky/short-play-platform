/**
 * 小说导入后的本地创作分析：从章节正文归纳故事方案、人物、关系、事件与分集建议。
 *
 * 不调用模型：人名、称谓、地点与冲突句都从原文取证，填不满的字段明确留「待复核」，
 * 不把推测写成事实。分析结果只用于写入故事创作，不保存小说全文。
 */

import {
  groupChaptersForEpisodes,
  planEpisodesFromChapters,
  summarize,
  type NovelChapter,
} from './novel-import'
import type { EpisodePlanItem } from './episode-plan'

export interface NovelCastProfile {
  name: string
  identity: string
  personality: string
  goal: string
  arc: string
  look: string
  costume: string
  setting: string
  /** 原文没有稳定姓名时生成的结构占位，必须在页面上标明待命名、待复核。 */
  provisional?: boolean
}

export interface NovelRelationProfile {
  id: string
  from: string
  to: string
  type: string
  startEp: string
  change: string
  /** 由角色功能推断、原文没有明确关系表述时置为真。 */
  provisional?: boolean
}

export interface NovelReadiness {
  /** 是否具备进入故事创作的最低结构；占位也算结构，但会要求复核。 */
  ok: boolean
  /** 是否含待命名人物、推断关系或待补事件。 */
  needsReview: boolean
  /** 无法自动补齐、需要人工处理的缺项。 */
  missing: string[]
  /** 结构占位数量，入口与故事页用同一个口径提示。 */
  provisional: number
  note: string
}

export interface NovelChapterEvent {
  ep: number
  title: string
  summary: string
}

export interface NovelAnalysis {
  story: Record<string, string>
  cast: NovelCastProfile[]
  relations: NovelRelationProfile[]
  events: NovelChapterEvent[]
  boardItems: EpisodePlanItem[]
  protagonist: string
  stats: { characters: number; relations: number; events: number; chapters: number }
  readiness: NovelReadiness
  notes: string[]
}

const STOP_NAMES = new Set([
  '自己', '什么', '怎么', '这样', '那样', '一个', '一种', '他们', '她们', '我们', '你们',
  '时候', '声音', '目光', '心里', '身上', '门口', '窗外', '房间', '城市', '世界', '故事',
  '事情', '东西', '地方', '母亲', '父亲', '老人', '男人', '女人', '孩子', '对方', '有人',
  '只见', '但是', '然后', '已经', '还是', '就是', '只是', '没有', '如果', '因为', '所以',
])

const SURNAMES = new Set(
  '赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞万支柯管卢莫经房裘缪干解应宗丁宣邓郁单杭洪包诸左石崔吉龚程嵇邢滑裴陆荣翁荀羊於惠甄家封芮羿储靳汲邴糜松井段富巫乌焦巴弓牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武符刘景詹束龙叶幸司韶郜黎蓟薄印宿白怀莆邰从鄂索咸籍赖卓蔺屠蒙池乔阴胥能苍双闻莘党翟谭贡劳逄姬申扶堵冉宰郦雍却璩桑桂濮牛寿通边扈燕冀郏浦尚农温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘匡国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚那简饶空曾毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公'.split(''),
)

const ACTION_WORDS =
  '说道|问道|答道|笑道|喊道|敲开|推开|走进|回到|站在|看着|拿起|转身|抬头|低头|点头|摇头|沉默|开口|起身|放下|回来|拿出|看见|听见|发现|想起|走到|跑到|说|道|问|答|喊|笑|看|走|站|坐|转|抬|低|沉|冷|轻|叹|想|回|到|拿|攥|推|拉|跑|停|等|皱'

const APPEARANCE_WORDS = /穿|外套|裙|西装|制服|围巾|帽|头发|长发|短发|眼睛|眼神|脸色|苍白|身形|瘦|高挑|眉眼|手指|胡子|眼镜/
const AGE_WORDS = /(\d{1,2})\s*岁|二十[一二三四五六七八九]?岁|三十[一二三四五六七八九]?岁|四十[一二三四五六七八九]?岁/
const ROLE_WORDS: Array<[RegExp, string]> = [
  [/母亲|妈妈|娘/, '母亲'],
  [/父亲|爸爸|爹/, '父亲'],
  [/妻子|太太|老婆/, '妻子'],
  [/丈夫|先生|老公/, '丈夫'],
  [/儿子/, '儿子'],
  [/女儿/, '女儿'],
  [/哥哥|大哥/, '哥哥'],
  [/姐姐|大姐/, '姐姐'],
  [/弟弟/, '弟弟'],
  [/妹妹/, '妹妹'],
  [/朋友|好友|闺蜜|旧友/, '朋友'],
  [/同事/, '同事'],
  [/上司|老板|领导/, '上司'],
  [/下属|助理/, '下属'],
  [/老师|教师/, '老师'],
  [/学生/, '学生'],
  [/师父|师傅/, '师父'],
  [/徒弟/, '徒弟'],
  [/邻居/, '邻居'],
  [/恋人|男友|女友|前男友|前女友|未婚夫|未婚妻/, '恋人'],
  [/仇人|敌人|对手|凶手/, '对手'],
  [/搭档|伙伴/, '搭档'],
  [/记者/, '记者'],
  [/警察|警探|刑警/, '警察'],
  [/医生|大夫/, '医生'],
  [/律师/, '律师'],
  [/侦探/, '侦探'],
  [/演员|明星/, '演员'],
  [/作家|编剧/, '作家'],
]

const THEME_RULES: Array<[RegExp, string]> = [
  [/悬疑|案件|失踪|真相|凶手|秘密|调查|证据|记者|警察|推理/, '真相与代价'],
  [/爱情|恋爱|喜欢|心动|告白|离婚|分手|婚约|未婚/, '爱与选择'],
  [/母亲|父亲|家人|亲人|回家|团圆|血缘|养育/, '亲情与和解'],
  [/公司|职场|项目|升职|同事|创业|裁员|面试/, '成长与取舍'],
  [/朝堂|皇宫|权谋|将军|江湖|门派|门派|天下/, '权谋与忠义'],
  [/校园|学生|老师|青春|高考|毕业/, '青春与成长'],
]

function compact(text: string): string {
  return String(text ?? '').replace(/\r\n?/g, '\n').replace(/[ \t\u3000]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim()
}

function sentencesOf(text: string): string[] {
  return compact(text)
    .split(/(?<=[。！？!?])|\n+/)
    .map((row) => row.trim())
    .filter(Boolean)
}

function firstSentence(text: string, limit = 90): string {
  const first = sentencesOf(text)[0] ?? compact(text)
  return clip(first, limit)
}

function lastSentence(text: string, limit = 90): string {
  const rows = sentencesOf(text)
  return clip(rows.at(-1) ?? compact(text), limit)
}

function clip(text: string, limit: number): string {
  const clean = String(text ?? '').replace(/\s+/g, ' ').trim()
  return clean.length > limit ? `${clean.slice(0, limit)}…` : clean
}

/** 多行字段（梗概、事件、节点）保留换行，不能压成一段。 */
function clipMultiline(text: string, limit: number): string {
  const clean = String(text ?? '')
    .replace(/\r\n?/g, '\n')
    .replace(/[ \t\u3000]+/g, ' ')
    .replace(/ *\n */g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
  return clean.length > limit ? `${clean.slice(0, limit)}…` : clean
}

/** 章节标题去掉「第一章」「##」前缀，故事页与分集建议已有独立集号，避免重复。 */
function chapterName(chapter: NovelChapter): string {
  const raw = String(chapter.title ?? '').trim()
  const clean = raw
    .replace(/^#{1,3}\s*/, '')
    .replace(/^第[0-9零一二三四五六七八九十百千]+[章回节]\s*/, '')
    .trim()
  return clean || raw || `第${chapter.no}章`
}

function candidateName(segment: string): string {
  let text = segment.replace(/^[\s\S]*[，。！？；：、\n“”"'（）()\s]/, '')
  text = text.replace(/^(一个|一名|一位|那个|这个|这人|那人|只见|那|这)/, '')
  text = text.replace(/([的地得了着儿])+$/, '')
  /** 主语后常紧跟两字动作或状语，先剥掉，避免把「林晚敲开」「陆沉低声」当成姓名。 */
  text = text.replace(/(敲开|推开|走进|回到|站在|看着|拿起|转身|抬头|低头|点头|摇头|沉默|开口|起身|放下|回来|拿出|看见|听见|发现|想起|走到|跑到|低声|沉声|冷声|轻声|淡淡|微微|冷冷|慢慢|缓缓|轻轻|小心翼翼|激动|显然|竟然|忽然|猛地|顿时|连忙)$/, '')
  if (text.length > 4) text = text.slice(0, 4)
  if (text.length >= 2 && /[显居竟正也都便就又却还在不没忽猛顿忙微看想知说问答道喊叹的]$/.test(text)) {
    text = text.slice(0, -1)
  }
  return /^[\u4e00-\u9fa5]{2,4}$/.test(text) ? text : ''
}

function guessSpeaker(fragment: string): string {
  if (!fragment) return ''
  const verbs = ['低声道', '沉声道', '冷声道', '说道', '问道', '答道', '笑道', '喊道', '开口', '回话', '喃喃', '说', '道', '问', '答', '喊', '叹']
  /** 取最靠后的说话动词，不能按词表顺序命中前面的上一句。 */
  let verbAt = -1
  for (const verb of verbs) {
    const at = fragment.lastIndexOf(verb)
    if (at > verbAt) verbAt = at
  }
  if (verbAt <= 0) return ''
  return candidateName(fragment.slice(0, verbAt))
}

/** 引号对白前后的叙述里提取说话人，小说没有「姓名：台词」格式时靠这一层。 */
function quotedSpeakerNames(text: string): string[] {
  const out: string[] = []
  const regex = /[“"]([^”"\n]{1,200})[”"]/g
  let match: RegExpExecArray | null
  while ((match = regex.exec(text))) {
    const before = text.slice(Math.max(0, match.index - 26), match.index)
    const after = text.slice(match.index + match[0].length, match.index + match[0].length + 20).split('“')[0]
    const name = guessSpeaker(before) || guessSpeaker(after)
    if (name) out.push(name)
    if (out.length >= 160) break
  }
  return out
}

function subjectNames(text: string): string[] {
  const out: string[] = []
  const regex = new RegExp(`(?:^|[，。！？；：、\\n“”"（）()\\s])([\\u4e00-\\u9fa5]{2,4}?)(?=${ACTION_WORDS})`, 'g')
  let match: RegExpExecArray | null
  while ((match = regex.exec(text))) {
    const name = candidateName(match[1])
    if (name) out.push(name)
    if (out.length >= 300) break
  }
  return out
}

/** 人名按「对白说话人权重 3、动作主语权重 1」计分；有姓氏的短名优先保留。 */
export function extractNovelNames(text: string, limit = 6): string[] {
  const scores = new Map<string, number>()
  const add = (name: string, weight: number) => {
    if (!name || STOP_NAMES.has(name)) return
    if (!SURNAMES.has(name[0]) && !scores.has(name)) return
    scores.set(name, (scores.get(name) ?? 0) + weight)
  }
  for (const name of quotedSpeakerNames(text)) add(name, 3)
  for (const name of subjectNames(text)) add(name, 1)
  return [...scores.entries()]
    .filter(([name, score]) => SURNAMES.has(name[0]) || score >= 3)
    .sort((left, right) => right[1] - left[1])
    .slice(0, limit)
    .map(([name]) => name)
}

function sentencesFor(rows: string[], name: string, protagonist: boolean): string[] {
  const own = rows.filter((row) => row.includes(name))
  if (own.length) return own
  return protagonist ? rows.filter((row) => /他|她|主角/.test(row)) : []
}

/** 主角优先取第一章第一个有名字的动作主语；对白里最常出现的人不一定是叙事主角。 */
function protagonistOf(chapters: NovelChapter[], names: string[]): string {
  if (!names.length) return '主角'
  const firstText = chapters[0]?.body ?? ''
  const firstSubject = subjectNames(firstText)[0]
  if (firstSubject && names.includes(firstSubject)) return firstSubject
  const firstHit = names
    .map((name) => ({ name, at: firstText.indexOf(name) }))
    .filter((row) => row.at >= 0)
    .sort((left, right) => left.at - right.at)[0]
  return firstHit?.name ?? names[0]
}

const OCCUPATIONS = new Set(['记者', '警察', '医生', '律师', '侦探', '演员', '作家', '上司', '下属', '老师', '学生', '同事'])

/** 称谓只在「姓名 + 是/作为/成了 + 称谓」的近距离里生效，避免把「她母亲」误当成主角身份。 */
function roleOf(sentences: string[], name: string, protagonist: boolean): string {
  for (const sentence of sentences) {
    const at = sentence.indexOf(name)
    if (at < 0) continue
    const tail = sentence.slice(at + name.length, at + name.length + 14)
    for (const [pattern, label] of ROLE_WORDS) {
      if (protagonist && !OCCUPATIONS.has(label)) continue
      if (pattern.test(tail)) return label
    }
  }
  return ''
}

function goalOf(sentences: string[]): string {
  for (const sentence of sentences) {
    const hit = sentence.match(/(?:必须|需要|想要|要|为了|决定|试图|寻找|查清|保护|逃离|救出|找到|复仇)(.{2,50})/)
    if (hit) return clip(hit[0], 70)
  }
  return '推动故事前进，具体目标待复核'
}

function personalityOf(text: string): string {
  const traits = ['冷静', '温柔', '倔强', '沉默', '敏感', '果断', '狡猾', '善良', '孤独', '坚强', '脆弱', '克制', '冲动', '谨慎', '多疑', '幽默', '冷淡', '热情', '固执', '聪明', '天真', '狠辣', '勇敢', '怯懦']
  const found = traits.filter((trait) => text.includes(trait))
  return found.length ? `原文显露：${found.slice(0, 4).join('、')}；需在人物体系复核` : '性格随剧情推进逐步显露，待复核'
}

function lookOf(sentences: string[]): string {
  const hit = sentences.find((row) => APPEARANCE_WORDS.test(row))
  return hit ? clip(hit, 90) : '原文未明确描写，待美术复核'
}

function costumeOf(sentences: string[]): string {
  const hit = sentences.find((row) => /穿|外套|裙|西装|制服|围巾|帽/.test(row))
  return hit ? clip(hit, 90) : '原文未明确描写，待造型复核'
}

function settingOf(text: string): string {
  const age = text.match(AGE_WORDS)?.[0] ?? ''
  const build = ['高挑', '瘦削', '瘦弱', '魁梧', '娇小', '清瘦', '结实'].find((word) => text.includes(word)) ?? ''
  const parts = [age, build && `体态${build}`].filter(Boolean)
  return parts.length ? parts.join(' · ') : '年龄与体态未明确，待复核'
}

function arcOf(name: string, chapters: NovelChapter[]): string {
  const hits = chapters.filter((chapter) => chapter.body.includes(name))
  if (!hits.length) return '随主线推进完成立场变化，待复核'
  const first = hits[0]
  const last = hits.at(-1) ?? first
  return clip(`第${first.no}章「${first.title}」到第${last.no}章「${last.title}」：${firstSentence(first.body, 50)} → ${lastSentence(last.body, 60)}`, 170)
}

function themeOf(text: string): string {
  let best = '选择与代价'
  let top = 0
  for (const [pattern, label] of THEME_RULES) {
    const count = (text.match(new RegExp(pattern.source, 'g')) ?? []).length
    if (count > top) {
      top = count
      best = label
    }
  }
  return best
}

const LOCATIONS = ['旧城', '老宅', '公寓', '楼道', '天台', '车站', '站台', '医院', '学校', '公司', '办公室', '咖啡馆', '餐厅', '酒店', '码头', '仓库', '巷子', '街道', '法院', '警局', '山村', '河边', '树林', '宫殿', '庭院', '客栈', '书房', '地下室', '电梯', '走廊', '广场', '机场']

function locationsOf(text: string): string[] {
  return LOCATIONS.filter((word) => text.includes(word)).slice(0, 4)
}

function conflictSentence(text: string, names: string[]): string {
  const rows = sentencesOf(text)
  const cues = /但|却|然而|阻止|不能|必须|秘密|隐瞒|威胁|失去|逃|查|真相|条件|交换|背叛|拒绝/
  const withName = rows.find((row) => cues.test(row) && names.some((name) => row.includes(name)))
  return clip(withName ?? rows.find((row) => cues.test(row)) ?? '', 110)
}

function relationsOf(chapters: NovelChapter[], names: string[], protagonist: string): NovelRelationProfile[] {
  if (!names.length) return []
  const all = compact(chapters.map((chapter) => chapter.body).join('\n'))
  const rows: NovelRelationProfile[] = []
  const seen = new Set<string>()
  const push = (from: string, to: string, type: string, startEp: string, change: string) => {
    if (!from || !to || from === to) return
    const key = `${from}→${to}`
    if (seen.has(key)) return
    seen.add(key)
    rows.push({ id: `relation-${rows.length + 1}`, from, to, type, startEp, change })
  }
  for (const sentence of sentencesOf(all)) {
    const present = names.filter((name) => sentence.includes(name))
    if (present.length < 2) continue
    const role = roleOf([sentence], present[0], present[0] === protagonist) || roleOf([sentence], present[1], present[1] === protagonist)
    if (!role) continue
    const chapter = chapters.find((row) => row.body.includes(sentence)) ?? chapters[0]
    push(present[0], present[1], role, String(chapter.no), '关系在原文中点明，具体变化待复核')
    if (rows.length >= 6) break
  }
  if (!rows.length) {
    const opponent = names.find((name) => name !== protagonist) ?? ''
    for (const name of names.filter((row) => row !== protagonist).slice(0, 2)) {
      const co = chapters.filter((chapter) => chapter.body.includes(protagonist) && chapter.body.includes(name))
      const type = name === opponent ? '主要对手' : '故事同伴'
      push(protagonist, name, type, String(co[0]?.no ?? 1), '由同场出现与主线关系推断，待复核')
    }
  }
  return rows
}

function castOf(chapters: NovelChapter[], names: string[], protagonist: string): NovelCastProfile[] {
  const all = compact(chapters.map((chapter) => chapter.body).join('\n'))
  const allSentences = sentencesOf(all)
  return names.map((name, index) => {
    const own = sentencesFor(allSentences, name, name === protagonist)
    const role = roleOf(own, name, index === 0)
    const identity = [index === 0 ? '主角' : index === 1 ? '主要人物' : '关键人物', role].filter(Boolean).join(' · ')
    return {
      name,
      identity,
      personality: personalityOf(own.join('') || all),
      goal: goalOf(own),
      arc: arcOf(name, chapters),
      look: lookOf(own),
      costume: costumeOf(own),
      setting: settingOf(own.join('') || all),
    }
  })
}

/** 分集建议补上人物、冲突与钩子：原规则只写标题和摘要，故事页仍要靠人补。 */
function buildBoard(chapters: NovelChapter[], target: number, names: string[]): EpisodePlanItem[] {
  const groups = groupChaptersForEpisodes(chapters, target)
  const base = planEpisodesFromChapters(chapters, target)
  return base.map((row, index) => {
    const group = groups[index] ?? [chapters[index] ?? chapters[0]]
    const text = group.map((chapter) => chapter.body).join('\n')
    const first = group[0]
    const last = group.at(-1) ?? first
    const present = names.filter((name) => text.includes(name)).slice(0, 5)
    return {
      ...row,
      title: chapterName(first),
      goal: clip(firstSentence(first.body, 100) || summarize(first.body, 100), 100),
      conflict: conflictSentence(text, names),
      events: clip(group.map((chapter) => `${chapterName(chapter)}：${summarize(chapter.body, 60)}`).join('；'), 300),
      characters: present.join('、'),
      development: `覆盖第${first.no}–${last.no}章`,
      result: lastSentence(last.body, 80),
      hook: lastSentence(last.body, 80),
      status: '待规划',
    }
  })
}

/** 原文没有稳定姓名或第二个人物时，补一个透明的角色占位，不伪造真实姓名。 */
function provisionalCast(name: string, identity: string, goal: string, arc: string): NovelCastProfile {
  return {
    name,
    identity,
    personality: '结构占位：原文未识别到稳定姓名，需补写性格与行为。',
    goal,
    arc,
    look: '结构占位：外观待设定。',
    costume: '结构占位：服装待设定。',
    setting: '年龄与体态未明确，待复核',
    provisional: true,
  }
}

/** 只保证故事门禁可继续，不把占位写成原文事实；页面必须把占位数量显示出来。 */
function ensureStoryStructure(
  cast: NovelCastProfile[],
  relations: NovelRelationProfile[],
  eventText: string,
  chapterCount: number,
): { cast: NovelCastProfile[]; relations: NovelRelationProfile[]; eventText: string; provisional: number } {
  const nextCast = [...cast]
  const nextRelations = [...relations]
  let nextEventText = eventText
  const lead = nextCast[0]?.name || '主角（待命名）'
  let provisional = nextCast.filter((row) => row.provisional).length

  if (!nextCast.length) {
    nextCast.push(
      provisionalCast('主角（待命名）', '主角 · 结构占位', '推动故事前进，具体目标待复核', '从被动应对到主动选择，待复核'),
      provisionalCast('对手（待命名）', '主要对手 · 结构占位', '阻止主角改变现状，具体目标待复核', '与主角对立并在结局被迫选择，待复核'),
    )
    provisional += 2
  } else if (nextCast.length < 2) {
    nextCast.push(
      provisionalCast('对手（待命名）', '主要对手 · 结构占位', `与${lead}形成主要冲突，具体目标待复核`, '与主角对立并在结局被迫选择，待复核'),
    )
    provisional += 1
  }

  if (!nextRelations.length && nextCast.length >= 2) {
    nextRelations.push({
      id: 'relation-provisional-1',
      from: nextCast[0].name,
      to: nextCast[1].name,
      type: '主要冲突（结构占位）',
      startEp: '1',
      change: '由角色功能推断，原文未明确关系，待复核',
      provisional: true,
    })
    provisional += 1
  }

  const eventLines = nextEventText.split(/\n|；|;/).map((row) => row.trim()).filter(Boolean)
  if (eventLines.length < 2 && chapterCount > 0) {
    const seed = eventLines[0]?.replace(/^第\s*\d+\s*集\s*[｜|:：]\s*/, '') || '补一件推动主线升级的事件'
    nextEventText = [...eventLines, `第1集｜待补事件（由章节摘要拆分，待复核）：${seed}`].join('\n')
    provisional += 1
  }

  return { cast: nextCast, relations: nextRelations, eventText: nextEventText, provisional }
}

export function analyzeNovel(
  chapters: NovelChapter[],
  targetEpisodes: number,
  options: { fileName?: string; genre?: string } = {},
): NovelAnalysis {
  const all = compact(chapters.map((chapter) => chapter.body).join('\n'))
  const extracted = extractNovelNames(all)
  const protagonist = protagonistOf(chapters, extracted)
  const names = protagonist === '主角' ? extracted : [protagonist, ...extracted.filter((name) => name !== protagonist)]
  const baseCast = castOf(chapters, names, protagonist)
  const baseRelations = relationsOf(chapters, names, protagonist)
  const first = chapters[0]
  const last = chapters.at(-1) ?? first
  const firstSummary = firstSentence(first?.body ?? '', 90)
  const lastSummary = lastSentence(last?.body ?? '', 90)
  const theme = themeOf(all)
  const storyTheme = options.genre?.trim() || theme
  const locations = locationsOf(all)
  const conflict = conflictSentence(all, names)
  const chapterTitles = chapters.map((chapter) => chapterName(chapter)).filter(Boolean)
  const middle = chapterTitles.slice(1, -1).slice(0, 5)
  const events = chapters.slice(0, 24).map((chapter) => ({
    ep: chapter.no,
    title: chapterName(chapter),
    summary: summarize(chapter.body, 100),
  }))
  const baseEventText = events.map((event) => `第${event.ep}集｜${event.title}：${event.summary}`).join('\n')
  const ensured = ensureStoryStructure(baseCast, baseRelations, baseEventText, chapters.length)
  const cast = ensured.cast
  const relations = ensured.relations
  const eventText = ensured.eventText
  const nodes = [0.25, 0.5, 0.75, 1]
    .map((ratio) => chapters[Math.min(chapters.length - 1, Math.max(0, Math.ceil(chapters.length * ratio) - 1))])
    .filter((chapter, index, list) => chapter && list.findIndex((row) => row.no === chapter.no) === index)
    .map((chapter) => `第${chapter.no}章「${chapterName(chapter)}」：${summarize(chapter.body, 60)}`)
    .join('\n')

  const story: Record<string, string> = {
    oneLine: clip(
      `${firstSummary}${chapters.length > 1 && lastSummary !== firstSummary ? `……${lastSummary}` : ''}`,
      160,
    ),
    synopsis: clipMultiline(
      chapters.map((chapter) => `第${chapter.no}章「${chapterName(chapter)}」：${summarize(chapter.body, 90)}`).join('\n'),
      1600,
    ),
    theme: storyTheme,
    background: clip(
      `故事从「${firstSummary}」开始，主要发生在${locations.length ? locations.join('、') : '旧城与室内空间'}，围绕「${theme}」展开。`,
      300,
    ),
    mainline: clip(
      `以${protagonist}为中心：${firstSummary}${middle.length ? `随后经历「${middle.join('」「')}」` : ''}，最后${lastSummary}`,
      420,
    ),
    conflict: conflict || `主角要${cast[0]?.goal ?? '改变现状'}，但环境与对手不断阻止，冲突在关系与真相之间升级。`,
    ending: clip(`结局收束在：${lastSummary}`, 260),
    events: eventText,
    pace: '按章节推进，每集一个阶段结果，集末留钩子。',
    castArc: cast[0] ? cast[0].arc : '人物关系与立场随主线推进变化，待复核。',
    nodes,
  }

  const storyFields = ['oneLine', 'synopsis', 'theme', 'background', 'mainline', 'conflict', 'ending']
  const missingStory = storyFields.filter((key) => !String(story[key] ?? '').trim())
  const missing = [
    ...(missingStory.length ? [`故事字段缺少${missingStory.join('、')}`] : []),
    ...(cast.length < 2 ? ['核心人物不足两位'] : []),
    ...(!relations.length ? ['还没有人物关系'] : []),
    ...(eventText.split(/\n|；|;/).filter((row) => row.trim()).length < 2 ? ['关键事件不足两件'] : []),
  ]
  const readiness: NovelReadiness = {
    ok: missing.length === 0,
    needsReview: ensured.provisional > 0 || missing.length > 0,
    missing,
    provisional: ensured.provisional,
    note: missing.length
      ? `还缺：${missing.join('、')}`
      : ensured.provisional
        ? `结构已可进入故事创作，其中 ${ensured.provisional} 处为待复核占位`
        : '故事结构已达到进入条件，可直接复核后确认',
  }
  const notes = [
    '故事方案由章节摘要归纳，未调用模型，可继续手改。',
    names.length ? `人物按对白与动作主语识别出 ${names.length} 位，关系按称谓与同场出现推断。` : '未识别到稳定人名，人物体系需手工补齐。',
    ...(ensured.provisional ? [`为保持流程可继续，已生成 ${ensured.provisional} 处待复核结构占位；请在故事创作中改名、补写或删除。`] : []),
  ]

  return {
    story,
    cast,
    relations,
    events,
    boardItems: buildBoard(chapters, Math.max(1, Math.trunc(targetEpisodes) || chapters.length), names),
    protagonist,
    stats: {
      characters: cast.length,
      relations: relations.length,
      events: eventText.split(/\n|；|;/).filter((row) => row.trim()).length,
      chapters: chapters.length,
    },
    readiness,
    notes,
  }
}
