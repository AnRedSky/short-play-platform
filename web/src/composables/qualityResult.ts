/** 质检结论的中文口径：报告结果在库里只存英文代码，界面一律说中文。 */
const QUALITY_RESULT_LABELS: Record<string, string> = {
  PASS: '通过',
  REVIEW_REQUIRED: '待复核',
  FAIL: '未通过',
}

export function qualityResultLabel(result: unknown): string {
  const key = String(result ?? '')
  return QUALITY_RESULT_LABELS[key] ?? (key || '待复核')
}
