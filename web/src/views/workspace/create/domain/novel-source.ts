/**
 * 小说改编原稿的本机保存：提交入口后仍能回撤查看每一章正文。
 *
 * 原稿全文不进工作区快照，避免每次自动保存都把数兆文本上传云端；这里优先放浏览器
 * 本地数据库，数据库不可用时退回本地存储。换设备或清缓存后只剩章节摘要，页面会明确提示。
 */

import type { ChapterMode, NovelChapter } from './novel-import'

export interface NovelSourceSnapshot {
  fileName: string
  fileType: string
  charCount: number
  mode: ChapterMode
  chapters: NovelChapter[]
  importedAt: string
  targetEpisodes: string
  genre: string
}

const DB_NAME = 'sp_novel_source_v1'
const STORE = 'sources'
const LOCAL_KEY = 'sp_novel_source_v1'
const ISSUE_KEY = 'sp_novel_source_issue_v1'
const OPEN_TIMEOUT = 1500
const WRITE_TIMEOUT = 2500

export interface NovelSourceSaveResult {
  ok: boolean
  message: string
  /** 数据库失败但本地存储兜底成功时为真，原稿仍可阅读。 */
  fallback?: boolean
}

function timeout<T>(promise: Promise<T>, ms: number, message: string): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(message)), ms)
    promise.then(
      (value) => {
        clearTimeout(timer)
        resolve(value)
      },
      (reason) => {
        clearTimeout(timer)
        reject(reason)
      },
    )
  })
}

function recordIssue(projectId: string, message: string): void {
  try {
    sessionStorage.setItem(`${ISSUE_KEY}:${projectId}`, message)
  } catch {
    // 状态记不住时仍保留页面内的即时提示。
  }
}

export function readNovelSourceIssue(projectId: string): string {
  if (!projectId) return ''
  try {
    return sessionStorage.getItem(`${ISSUE_KEY}:${projectId}`) || ''
  } catch {
    return ''
  }
}

export function clearNovelSourceIssue(projectId: string): void {
  if (!projectId) return
  try {
    sessionStorage.removeItem(`${ISSUE_KEY}:${projectId}`)
  } catch {
    // 忽略清理失败。
  }
}

function projectKey(projectId: string): string {
  return `${LOCAL_KEY}:${projectId}`
}

function normalize(input: unknown): NovelSourceSnapshot | null {
  if (!input || typeof input !== 'object') return null
  const row = input as Record<string, unknown>
  const rawChapters = Array.isArray(row.chapters) ? row.chapters : []
  const chapters: NovelChapter[] = []
  for (const item of rawChapters) {
    if (!item || typeof item !== 'object') continue
    const chapter = item as Record<string, unknown>
    const body = String(chapter.body ?? '')
    if (!body.trim()) continue
    chapters.push({
      no: Number(chapter.no) || chapters.length + 1,
      title: String(chapter.title ?? '').trim() || `第 ${chapters.length + 1} 章`,
      body,
      chars: Number(chapter.chars) || body.length,
    })
  }
  if (!chapters.length) return null
  return {
    fileName: String(row.fileName ?? '').trim(),
    fileType: String(row.fileType ?? '').trim(),
    charCount: Number(row.charCount) || chapters.reduce((sum, chapter) => sum + chapter.chars, 0),
    mode: row.mode === 'even' ? 'even' : 'chapters',
    chapters,
    importedAt: String(row.importedAt ?? ''),
    targetEpisodes: String(row.targetEpisodes ?? ''),
    genre: String(row.genre ?? ''),
  }
}

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('indexedDB unavailable'))
      return
    }
    const request = indexedDB.open(DB_NAME, 1)
    let settled = false
    const finish = (error?: Error) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      if (error) reject(error)
    }
    const timer = setTimeout(() => {
      finish(new Error('indexedDB open timeout'))
    }, OPEN_TIMEOUT)
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE)) request.result.createObjectStore(STORE)
    }
    request.onblocked = () => finish(new Error('indexedDB blocked by another tab'))
    request.onsuccess = () => {
      if (settled) {
        request.result.close()
        return
      }
      settled = true
      clearTimeout(timer)
      resolve(request.result)
    }
    request.onerror = () => finish(request.error ?? new Error('indexedDB open failed'))
  })
}

async function writeDb(projectId: string, snapshot: NovelSourceSnapshot): Promise<void> {
  const db = await openDb()
  try {
    await timeout(new Promise<void>((resolve, reject) => {
      const transaction = db.transaction(STORE, 'readwrite')
      transaction.objectStore(STORE).put(snapshot, projectId)
      transaction.oncomplete = () => resolve()
      transaction.onerror = () => reject(transaction.error ?? new Error('indexedDB write failed'))
      transaction.onabort = () => reject(transaction.error ?? new Error('indexedDB write aborted'))
    }), WRITE_TIMEOUT, 'indexedDB write timeout')
  } finally {
    db.close()
  }
}

async function readDb(projectId: string): Promise<NovelSourceSnapshot | null> {
  const db = await openDb()
  try {
    return await timeout(new Promise<NovelSourceSnapshot | null>((resolve, reject) => {
      const transaction = db.transaction(STORE, 'readonly')
      const request = transaction.objectStore(STORE).get(projectId)
      request.onsuccess = () => resolve(normalize(request.result))
      request.onerror = () => reject(request.error ?? new Error('indexedDB read failed'))
    }), WRITE_TIMEOUT, 'indexedDB read timeout')
  } finally {
    db.close()
  }
}

function writeLocal(projectId: string, snapshot: NovelSourceSnapshot): void {
  try {
    localStorage.setItem(projectKey(projectId), JSON.stringify(snapshot))
  } catch {
    // 本地存储不可用或超出配额：原稿查看降级为章节摘要，不阻塞入口提交。
  }
}

function readLocal(projectId: string): NovelSourceSnapshot | null {
  try {
    const raw = localStorage.getItem(projectKey(projectId))
    return raw ? normalize(JSON.parse(raw)) : null
  } catch {
    return null
  }
}

function clearLocal(projectId: string): void {
  try {
    localStorage.removeItem(projectKey(projectId))
  } catch {
    // 忽略清理失败。
  }
}

export async function saveNovelSource(projectId: string, snapshot: NovelSourceSnapshot): Promise<NovelSourceSaveResult> {
  if (!projectId) return { ok: false, message: '缺少项目编号，原稿没有保留。' }
  const clean = normalize(snapshot)
  if (!clean) return { ok: false, message: '原稿没有可保存的章节，未保留全文。' }
  try {
    await writeDb(projectId, clean)
    clearLocal(projectId)
    clearNovelSourceIssue(projectId)
    return { ok: true, message: '原稿已保留在本机。' }
  } catch (reason) {
    writeLocal(projectId, clean)
    if (readLocal(projectId)) {
      const message = reason instanceof Error && reason.message.includes('blocked')
        ? '本机数据库被占用，原稿已改用本地存储暂存。'
        : '本机数据库暂不可用，原稿已改用本地存储暂存。'
      recordIssue(projectId, message)
      return { ok: true, message, fallback: true }
    }
    const message = reason instanceof Error && reason.message.includes('timeout')
      ? '原稿保存超时，本次没有保留全文；故事创作不受影响，可稍后重试。'
      : '原稿没有保留成功；故事创作不受影响，可稍后重试。'
    recordIssue(projectId, message)
    return { ok: false, message }
  }
}

export async function readNovelSource(projectId: string): Promise<NovelSourceSnapshot | null> {
  if (!projectId) return null
  try {
    const row = await readDb(projectId)
    if (row) return row
  } catch {
    // 数据库不可用时继续读本地存储。
  }
  return readLocal(projectId)
}

export async function clearNovelSource(projectId: string): Promise<void> {
  if (!projectId) return
  clearLocal(projectId)
  try {
    const db = await openDb()
    await new Promise<void>((resolve, reject) => {
      const transaction = db.transaction(STORE, 'readwrite')
      transaction.objectStore(STORE).delete(projectId)
      transaction.oncomplete = () => resolve()
      transaction.onerror = () => reject(transaction.error ?? new Error('indexedDB delete failed'))
    })
    db.close()
  } catch {
    // 数据库不可用时本地存储已经清理。
  }
}
