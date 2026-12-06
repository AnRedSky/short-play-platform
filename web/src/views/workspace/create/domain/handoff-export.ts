/** 生产交接清单：把定稿页六类需求整理成可直接交给制片的文本文件。 */
import type { NeedGroup } from './final-cut'

export interface HandoffExportInput {
  projectName?: string
  version?: string
  handoffAt?: string
  exportedAt?: string
  groups: NeedGroup[]
}

/** 文件名去掉系统不允许的字符，保留书名号，便于在下载目录里认出来。 */
export function handoffFileName(input: HandoffExportInput): string {
  const name = String(input.projectName || '未命名项目')
    .replace(/[\\/:*?"<>|]/g, '-')
    .trim()
  const version = String(input.version || '').replace(/^v/i, '').trim()
  return `《${name}》生产交接清单${version ? `-第${version}版` : ''}.md`
}

export function buildHandoffPackage(input: HandoffExportInput): string {
  const groups = input.groups
  const total = groups.reduce((sum, group) => sum + group.items.length, 0)
  const version = String(input.version || '').replace(/^v/i, '').trim()
  const lines: string[] = [
    `# 《${input.projectName || '未命名项目'}》生产交接清单`,
    '',
    `- 剧本版本：${version ? `第 ${version} 版` : '未标注'}`,
    `- 交接时间：${input.handoffAt || '尚未确认交接'}`,
    `- 导出时间：${input.exportedAt || ''}`,
    `- 需求合计：${groups.length} 类 ${total} 项`,
    '',
    '> 标「待补」的字段尚未在档案里补全，移交时按缺口安排；已确认交接的，以快照版本为准。',
    '',
  ]

  for (const group of groups) {
    lines.push(`## ${group.key}（${group.items.length} 项）`, '')
    if (group.note) lines.push(`> ${group.note}`, '')
    if (group.pending) {
      lines.push(`待补：另有 ${group.pending} 处正文信息未写全，不并入需求项。`, '')
    }
    if (!group.items.length) {
      lines.push('本类暂无需求。', '')
      continue
    }
    group.items.forEach((item, index) => {
      lines.push(`### ${index + 1}. ${item.name}`)
      if (item.subtitle) lines.push('', `来源：${item.subtitle}`)
      const fields = item.fields.filter((field) => field.value || field.label)
      if (fields.length) {
        lines.push('')
        for (const field of fields) {
          lines.push(`- ${field.label}：${field.value || '（待补）'}`)
        }
      }
      if (item.note) lines.push('', `补充说明：${item.note}`)
      lines.push('')
    })
  }

  lines.push('---', '', '本清单由剧本工作台按定稿版本生成，字段缺口已在对应条目标出。')
  return lines.join('\n')
}
