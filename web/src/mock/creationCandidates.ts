/** 智能编剧助手的候选内容库：全部为结构化候选，进入候选区由用户处置，不直接覆盖正式稿。 */
import type { Candidate } from '../domain/creation/types'

export interface CandidateContext {
  ep: number
  episodeTitle: string
  sceneId: string
  sceneSlug: string
  sceneAction: string
  sellingPoint: string
  synopsis: string
  risk: string
}

function stamp(): string {
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

export function initialCandidates(): Candidate[] {
  return [
    {
      id: 'CD-01',
      skill: '分集创作',
      title: '第 3 集结尾可以更狠一点',
      target: '第 3 集 · 结尾悬念',
      ep: 3,
      content:
        '现在的结尾是「签名日期比她入职早三年」，信息是对的，但观众还缺一个当场反应。建议把签名页直接推到周叔面前，让他的手先抖，再切黑。三个方向：\n1. 温以宁把档案合上，问周叔「上一任代班主管姓什么」——他答「姓温」。\n2. 她把签名页折起来放进工牌后面，第二天照常上班。\n3. 档案室灯灭，她在黑暗里听见有人用钥匙开门。',
      suggestion: '方向 1 能把同名伏笔提前，且不增加新场景；方向 3 悬念更强但需要第 4 集接住。',
      applyField: 'episode.cliffhanger',
      applyValue: '温以宁合上档案，问周叔「上一任代班主管姓什么」；周叔说「姓温」。',
      diff: {
        before: '签名日期比她入职早三年。',
        after: '她问周叔上一任代班主管姓什么，周叔答「姓温」。',
      },
      status: '待处理',
      createdAt: '10:08',
    },
    {
      id: 'CD-02',
      skill: '剧本创作',
      title: '第 3 集 S02 的动作可以替掉一句解释',
      target: '第 3 集 · S02 缺了四页',
      ep: 3,
      sceneId: 'E03-S02',
      content:
        '现在周叔用「档案不会自己少页」解释，信息正确但态度太稳。把解释换成动作：他进门后先去摸档案柜的锁，再回答。这样观众会先看见他心虚。建议改写：\n\n周叔走到柜前，用指腹蹭了一下锁孔，才说「档案不会自己少页」。温以宁注意到他指腹上有蓝色印泥。',
      suggestion: '用一个动作同时完成心虚、印泥伏笔和空间关系，不需要增加台词。',
      applyField: 'scene.action',
      applyValue:
        '周叔走到档案柜前，用指腹蹭了一下锁孔，才说「档案不会自己少页」。温以宁看见他指腹上有一小块蓝色印泥。',
      diff: {
        before: '周叔站在门口，手里的钥匙还没拔。',
        after: '周叔走到柜前蹭锁孔，指腹留下蓝色印泥。',
      },
      status: '待处理',
      createdAt: '10:10',
    },
    {
      id: 'CD-03',
      skill: '剧本分析',
      title: '第 3 集最贵的一秒在哪',
      target: '第 3 集 · 节奏诊断',
      ep: 3,
      content:
        '本集信息量集中在 S03，但情绪没有落点。最贵的一秒不是签名出现，而是温以宁发现自己可能早就参与过这件事。建议在 S03 结尾给她一个静止镜头：她把档案抱在怀里，先看签名，再看自己的手。\n\n另外 S01 的规则解释可以砍掉两句，把时间让给这个静止镜头。',
      suggestion: '先砍 S01 的两句解释，再补 S03 的两秒静止，整体时长不变。',
      status: '待处理',
      createdAt: '10:12',
    },
  ]
}

export function candidateForSkill(skill: string, ctx: CandidateContext): Candidate {
  const id = `CD-${Date.now().toString().slice(-6)}`
  const base = { id, skill, status: '待处理' as const, createdAt: stamp() }
  const epLabel = ctx.ep ? `第 ${ctx.ep} 集` : '当前集'

  switch (skill) {
    case '创作引导':
      return {
        ...base,
        title: '下一步先做什么',
        target: '全局 · 创作引导',
        content:
          '按已有成果判断，当前不需要重写故事方案，也不建议继续加集。优先顺序：\n1. 先修第 3 集的高危逻辑问题，否则全剧审核一定被卡。\n2. 补录第 13 集铁门状态，保证第 12 集之后不再出现「虚掩」。\n3. 前两项完成后再发起全剧审核，避免一次收到十几条重复问题。',
        suggestion: '先把会阻塞定稿的两项清掉，再跑全剧审核，返工成本最低。',
      }
    case '创意拓展':
      return {
        ...base,
        title: '把「替谁承担」再推一层',
        target: '故事构思 · 核心卖点',
        content:
          `现在的卖点是「一枚日期矛盾的邮戳」，偏向悬疑钩子。可以再补一层情绪卖点：每个人都在替别人承担——顾迟替姐姐、温以宁替母亲、周叔替家人、小满替同学。\n\n建议卖点改为：一枚邮戳揭开十年前旧案，也揭开四个人「替别人活」的秘密。\n\n风险：情绪卖点会让前半段显得慢，需要在第 1 集就用小满的替罪事件埋一句。`,
        suggestion: '悬疑钩子负责拉新，情绪卖点负责留存，两层不要互相替代。',
        applyField: 'idea.sellingPoint',
        applyValue: '一枚邮戳揭开十年前旧案，也揭开四个人「替别人活」的秘密。',
        diff: {
          before: ctx.sellingPoint,
          after: '一枚邮戳揭开十年前旧案，也揭开四个人「替别人活」的秘密。',
        },
      }
    case '故事构建':
      return {
        ...base,
        title: '结局可以少一点胜利感',
        target: '故事方案 · 梗概',
        content:
          '当前梗概的收尾是「真相公开、各自承担」，方向对，但「各自承担」还停留在概念。建议补一个具体代价：顾迟失去修表铺、温以宁复职但不再代笔、周叔退休、小满转学。\n\n这样结局不是赢了案子，而是每个人用生活付账。\n\n如果担心太丧，可以在最后一集保留一个轻的动作：顾迟教小满修表。',
        suggestion: '把「承担」写成四件具体的生活变化，观众才记得住。',
        applyField: 'story.synopsis',
        applyValue:
          '顾迟在旧城区开修表铺，靠修别人的时间维持生活。一封退回三次的信让顾迟与温以宁相遇，邮戳时间与十年前的坠楼案对不上。两人顺着缺页、印章、协议查到沈曼，也查到顾迟自己改过记录。真相在听证会上公开，代价是修表铺关门、温以宁复职但不再代笔、周叔退休、小满转学。雨停的清晨，顾迟把钥匙交给温以宁，把最后一封信寄给十年后的自己。',
        diff: {
          before: ctx.synopsis.slice(0, 80) + '…',
          after: '结局补四件具体的生活代价，把「承担」落到人物身上。',
        },
      }
    case '人物创作':
      return {
        ...base,
        title: '给沈曼一个不体面的瞬间',
        target: '人物设计 · 沈曼',
        content:
          '沈曼现在每次出场都很稳，缺少裂缝。建议在第 14 集烧信时加一个小动作：她先用手去接掉下来的火星，被烫到才想起自己不该碰。\n\n这个动作说明她也会怕，只是不允许自己表现出来。第 15 集被带走时，可以让她把同一只手藏进袖子里。',
        suggestion: '一个烫伤动作贯穿两集，比再加一段独白有效。',
      }
    case '剧情创作':
      return {
        ...base,
        title: '第 11 集抢信可以更早失败',
        target: '剧情设计 · 第 11 集',
        content:
          '现在抢信发生在柜台，温以宁拦不住。建议把失败提前到第 10 集结尾：她发现调档函上的签名是顾迟的，观众先知道她被授权骗了，第 11 集再看她拦，会更疼。\n\n同时给程野一个理由：他不是来抢信，是来执行顾迟签过的授权。',
        suggestion: '把「被谁骗」提前一集，主角的道德压力更重。',
      }
    case '分集创作':
      return {
        ...base,
        title: `${epLabel}结尾换一个动作钩子`,
        target: `${epLabel} · 结尾悬念`,
        ep: ctx.ep,
        content:
          `当前结尾是「${ctx.episodeTitle}」的信息钩子，方向可用。为了让 90 秒收得更硬，建议改成动作钩子：让人物在最后一秒做一个不可逆的动作。\n\n可选：\n1. 顾迟把记录纸折成两半，塞进表壳。\n2. 温以宁把工牌摘下来，放进信封。\n3. 周叔把钥匙扔进雨里，转身就走。`,
        suggestion: '动作钩子比信息钩子更适合竖屏，最后一秒不需要观众思考。',
        applyField: 'episode.cliffhanger',
        applyValue: '顾迟把原始记录折成两半塞进表壳，表针在这一刻停住。',
        diff: {
          before: ctx.episodeTitle,
          after: '顾迟把原始记录塞进表壳，表针停住。',
        },
      }
    case '剧本创作':
      return {
        ...base,
        title: `${epLabel} S${ctx.sceneId.slice(-2)} 的动作再具体一点`,
        target: `${epLabel} · ${ctx.sceneSlug}`,
        ep: ctx.ep,
        sceneId: ctx.sceneId,
        content:
          `当前动作描述是概括性的，演员和分镜都拿不到可拍的信息。建议补三件事：手在做什么、雨声有没有变化、谁先看谁。\n\n改写示例：\n顾迟把信翻到背面，指腹压在铅笔字上。雨声突然小了，他抬头，温以宁正站在门里看他。两个人谁都没先开口。`,
        suggestion: '动作、声音、视线三件事各补一个，场景立刻能拍。',
        applyField: 'scene.action',
        applyValue: '顾迟把信翻到背面，指腹压在铅笔字上。雨声突然小了，他抬头，温以宁正站在门里看他，两个人谁都没先开口。',
        diff: {
          before: ctx.sceneAction,
          after: '补手部动作、雨声变化与两次视线，场景可拍。',
        },
      }
    case '剧本分析':
      return {
        ...base,
        title: `${epLabel}的对白密度偏高`,
        target: `${epLabel} · 对白质量`,
        ep: ctx.ep,
        content:
          '本集对白承担了太多信息，动作与停顿不足。建议每场至少留一次「答非所问」，让人物态度先出来，信息后出来。\n\n检查口径：单场超过 6 句对白就要拆，超过 3 个信息点就要删。',
        suggestion: '先删信息，再补停顿；不要靠加快语速解决密度。',
      }
    case '连续性检查':
      return {
        ...base,
        title: '有一处状态冲突会阻塞定稿',
        target: '剧情状态 · 天台铁门',
        content:
          `当前阻断项：${ctx.risk || '第 13 集复述与第 12 集修门状态冲突。'}\n\n影响范围：第 13 集 S02 的动作描述、第 15 集听证复述、第 16 集片尾道具清单。\n\n建议两种修法：\n1. 把第 13 集的复述改成「门已经修好，只能凭记忆复现」，让冲突变成人物困境。\n2. 删掉第 12 集修门，改为「门被换了锁，但钥匙在周叔手里」。\n\n推荐第一种，不改后续道具。`,
        suggestion: '优先把冲突改写成人物困境，而不是删掉已拍的场次。',
      }
    case '变更影响分析':
      return {
        ...base,
        title: '改第 12 集会影响哪些集',
        target: '变更影响 · 第 12 集',
        content:
          '如果把第 12 集「铁门被修好」改成「换了锁」，需要同步：\n- 第 13 集 S02 复述：门的状态描述；\n- 第 15 集听证：物证清单里的钥匙；\n- 第 16 集片尾：修表铺钥匙与邮局钥匙的区分。\n\n人物状态不受影响，道具状态需要新增一条「邮局钥匙：周叔持有 → 听证交出」。',
        suggestion: '这是场景级变更，影响 3 集文本与 1 条道具状态，不涉及人物弧光。',
      }
    default:
      return {
        ...base,
        skill: '创作引导',
        title: '先把当前模块补完整',
        target: '全局 · 创作引导',
        content: '建议先完成当前模块的必填项，再让助手生成跨模块内容，避免上下文不足。',
        suggestion: '补齐当前模块后再生成，采纳率更高。',
      }
  }
}
