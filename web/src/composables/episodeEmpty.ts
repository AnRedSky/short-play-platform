import type { Row } from '../services/types.ts'

/**
 * 分集表空的时候要说准话：一集没建、但已经有时间线的项目，
 * 界面上不能只说「这个项目还没有分集」，那会让人以为成片工作一点没开始。
 */
export function episodesEmptyCopy(episodeCount: number, timelines: Row[]): { title: string; hint: string } {
  if (episodeCount > 0 || !timelines.length) {
    return {
      title: '这个项目还没有分集',
      hint: '分集在项目工作台「剧本」阶段的分集规划里设定集数后生成；建集后这里会出现逐集的渲染、质检与输出入口。',
    }
  }
  const numbers = Array.from(
    new Set(timelines.map((row) => Number(row.ep ?? row.episode ?? 0)).filter((value) => value > 0)),
  ).sort((left, right) => left - right)
  const which = numbers.length ? `第 ${numbers.join('、')} 集` : '若干集'
  return {
    title: '还没有建集，但已有时间线',
    hint:
      `这个项目还没有建集，已经有${which}的时间线（共 ${timelines.length} 条）；` +
      '分集清单由剧本阶段的分集规划生成，时间线与成片不会在这里自动成行。' +
      '先去剧本阶段把分集补齐，再回到这里做逐集质检与输出。',
  }
}
