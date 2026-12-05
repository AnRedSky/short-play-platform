import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { analyzeImport } from '../../src/views/workspace/create/entry'

/** 验收样本就是仓库里的真实小说，改完规则层直接复跑这一条。 */
const novel = readFileSync('D:/works/AgentWorks/LocalDev/short-play-platform/data/story/诸天英灵录.txt', 'utf8')
const first = novel.search(/第\s*一\s*章/)

describe('真实小说样本的导入验收', () => {
  const text = novel.slice(first, first + 9000)
  const result = analyzeImport(text, 'script')

  it('判成结构化剧本而不是故事', () => {
    expect(result.target).toBe('script')
    expect(result.level).toBe('script')
    expect(result.score).toBeGreaterThan(80)
  })

  it('按章切集、按叙事切场，场里带对白', () => {
    expect(result.drafts.length).toBeGreaterThanOrEqual(3)
    expect(result.stats.scenes).toBeGreaterThanOrEqual(6)
    expect(result.stats.lines).toBeGreaterThanOrEqual(10)
    const firstScene = result.drafts[0].scenes[0]
    expect(firstScene.location).toBeTruthy()
    expect(firstScene.lines.length).toBeGreaterThan(0)
    expect(firstScene.lines.some((line) => line.char && line.char !== '旁白')).toBe(true)
  })

  it('章节标题不混进首场动作描述', () => {
    const action = result.drafts[0].scenes[0].action
    expect(action.startsWith('第一章')).toBe(false)
    expect(action.includes('第 一 章')).toBe(false)
  })

  it('说话人是人名，不是定语残片', () => {
    const speakers = result.drafts.flatMap((draft) =>
      draft.scenes.flatMap((scene) => scene.lines.map((line) => line.char)),
    )
    const dirty = speakers.filter((name) => /的$|地$|着$|的./.test(name ?? ''))
    expect(dirty).toEqual([])
    expect(speakers).toContain('金光上人')
  })

  it('人物表能读到真实角色，不止旁白', () => {
    const names = result.characters.map((row) => row.name)
    expect(names.length).toBeGreaterThan(1)
    expect(names).toContain('金光上人')
  })
})
