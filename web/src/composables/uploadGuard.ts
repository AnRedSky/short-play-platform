/**
 * 上传前置校验（AST-04）：口径来自后端 `/assets/upload-policy`，前端只做提示与拦截，
 * 真正裁决仍在服务端。两边用同一份白名单，才不会出现「界面能选、提交被拒」。
 */

export interface UploadPolicy {
  allowedExtensions: string[]
  allowedTypes: { extension: string; mimeTypes: string[]; kind: string }[]
  maxBytes: number
  quotaBytes: number
  typeErrorHint: string
  directUploadTtlMinutes: number
}

export const FALLBACK_POLICY: UploadPolicy = {
  allowedExtensions: ['.png', '.jpg', '.jpeg', '.webp', '.gif', '.mp4', '.mov', '.mp3', '.wav', '.txt', '.pdf'],
  allowedTypes: [],
  maxBytes: 500 * 1024 * 1024,
  quotaBytes: 0,
  typeErrorHint: '允许的类型：.png、.jpg、.jpeg、.webp、.gif、.mp4、.mov、.mp3、.wav、.txt、.pdf',
  directUploadTtlMinutes: 15,
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 兆'
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024 / 1024).toFixed(1)} 吉`
  return `${Math.max(bytes / 1024 / 1024, 0.1).toFixed(1)} 兆`
}

export function extensionOf(filename: string): string {
  const index = filename.lastIndexOf('.')
  return index >= 0 ? filename.slice(index).toLowerCase() : ''
}

/** 返回空串表示可以提交；否则返回给用户看的原因，禁止只禁用按钮不说原因。 */
export function uploadBlockReason(
  file: { name: string; size: number },
  policy: UploadPolicy,
  occupiedBytes = 0,
): string {
  const extension = extensionOf(file.name)
  if (!extension || !policy.allowedExtensions.includes(extension)) {
    return `不支持的文件类型「${extension || '无扩展名'}」；${policy.typeErrorHint}`
  }
  if (file.size <= 0) return '文件内容为空，请重新选择'
  if (policy.maxBytes > 0 && file.size > policy.maxBytes) {
    return `文件 ${formatBytes(file.size)} 超过单文件上限 ${formatBytes(policy.maxBytes)}，请先在本地压缩或切分`
  }
  if (policy.quotaBytes > 0 && occupiedBytes + file.size > policy.quotaBytes) {
    const left = Math.max(policy.quotaBytes - occupiedBytes, 0)
    return `本项目剩余空间 ${formatBytes(left)}，容纳不下该文件（${formatBytes(file.size)}）；请先清理素材或版本`
  }
  return ''
}

export function policyHint(policy: UploadPolicy): string {
  const size = formatBytes(policy.maxBytes)
  return `${policy.typeErrorHint}；单个文件不超过 ${size}`
}
