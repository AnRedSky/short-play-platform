/**
 * 小说改编到故事创作的轻量链路日志。
 *
 * 只记录阶段、计数、耗时与错误摘要，不记录小说正文、人物小传或完整故事内容；
 * 日志按项目放进浏览器会话存储，刷新页面后仍可复制给排查人员。
 */

export type StoryFlowStage =
  | 'entry.analysis.start'
  | 'entry.analysis.end'
  | 'entry.submit.start'
  | 'story.apply'
  | 'cast.import.start'
  | 'cast.import.one'
  | 'cast.import.end'
  | 'cast.import.failed'
  | 'story.gate'
  | 'story.confirm'
  | 'source.save'

export interface StoryFlowEntry {
  at: string
  traceId: string
  projectId: string
  stage: StoryFlowStage
  level: 'info' | 'warn' | 'error'
  detail: Record<string, unknown>
}

const KEY = 'sp_story_flow_log_v1'
const LIMIT = 80
let activeTrace = ''
let activeProject = ''

function readAll(): StoryFlowEntry[] {
  try {
    const raw = sessionStorage.getItem(KEY)
    const rows = raw ? JSON.parse(raw) : []
    return Array.isArray(rows) ? rows : []
  } catch {
    return []
  }
}

function writeAll(rows: StoryFlowEntry[]): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(rows.slice(-LIMIT)))
  } catch {
    // 日志写不进去不影响创作流程。
  }
}

export function beginStoryTrace(projectId: string): string {
  activeProject = projectId
  activeTrace = `story-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
  logStoryFlow('entry.submit.start', { projectId }, 'info')
  return activeTrace
}

/** 入口分析和提交共用一个追踪编号；同一项目连续重试不重新切分链路。 */
export function ensureStoryTrace(projectId: string): string {
  if (activeTrace && activeProject === projectId) return activeTrace
  activeProject = projectId
  activeTrace = `story-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
  return activeTrace
}

export function currentStoryTrace(): { traceId: string; projectId: string } {
  return { traceId: activeTrace, projectId: activeProject }
}

export function logStoryFlow(
  stage: StoryFlowStage,
  detail: Record<string, unknown> = {},
  level: 'info' | 'warn' | 'error' = 'info',
): void {
  const row: StoryFlowEntry = {
    at: new Date().toISOString(),
    traceId: activeTrace || 'story-unknown',
    projectId: activeProject,
    stage,
    level,
    detail,
  }
  const rows = [...readAll(), row]
  writeAll(rows)
  const logger = level === 'error' ? console.error : level === 'warn' ? console.warn : console.info
  logger(`[故事链路] ${stage}`, detail)
}

export function readStoryFlow(projectId: string, limit = LIMIT): StoryFlowEntry[] {
  return readAll()
    .filter((row) => !projectId || row.projectId === projectId)
    .slice(-limit)
}

export function storyFlowText(projectId: string): string {
  const rows = readStoryFlow(projectId)
  if (!rows.length) return '暂无故事链路诊断记录。'
  return rows
    .map((row) => {
      const detail = Object.entries(row.detail)
        .map(([key, value]) => `${key}=${typeof value === 'string' ? value : JSON.stringify(value)}`)
        .join(' ')
      return `${row.at} [${row.level}] ${row.stage} ${detail}`.trim()
    })
    .join('\n')
}
