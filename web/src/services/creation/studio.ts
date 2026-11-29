/**
 * 剧本创作工作台的数据访问层。
 *
 * 当前阶段没有真实创作接口，读写落在浏览器本地：文档整体保存，版本快照随版本记录存储。
 * 接入真实后端时只替换这一层，页面与领域推导不改。
 */
import { createStudioSeed } from '../../mock/creationStudio'
import type { StudioDoc } from '../../domain/creation/types'

const DOC_KEY = 'sp_script_studio_v1'
const SCHEMA = 3

interface Envelope {
  schema: number
  doc: StudioDoc
}

function seed(): StudioDoc {
  return createStudioSeed()
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

function isDoc(value: unknown): value is StudioDoc {
  const doc = value as StudioDoc | undefined
  return Boolean(doc?.work?.id && Array.isArray(doc?.episodes) && Array.isArray(doc?.scenes))
}

export const studioApi = {
  /** 读取创作文档；结构升级或本地数据损坏时回到基线，避免页面白屏。 */
  load(): StudioDoc {
    try {
      const raw = localStorage.getItem(DOC_KEY)
      if (!raw) return seed()
      const parsed = JSON.parse(raw) as Envelope
      if (parsed.schema !== SCHEMA || !isDoc(parsed.doc)) return seed()
      return parsed.doc
    } catch {
      return seed()
    }
  },

  async save(doc: StudioDoc): Promise<void> {
    const payload: Envelope = { schema: SCHEMA, doc: clone(doc) }
    localStorage.setItem(DOC_KEY, JSON.stringify(payload))
    await new Promise((resolve) => window.setTimeout(resolve, 140))
  },

  reset(): StudioDoc {
    localStorage.removeItem(DOC_KEY)
    return seed()
  },

  /** 版本快照只保留文档内容，工作元信息与版本台账始终以当前文档为准。 */
  snapshot(doc: StudioDoc): string {
    return JSON.stringify({
      idea: doc.idea,
      story: doc.story,
      cast: doc.cast,
      plot: doc.plot,
      statuses: doc.statuses,
      episodes: doc.episodes,
      scenes: doc.scenes,
      reviews: doc.reviews,
    })
  },

  /** 恢复快照：内容整体替换，工作身份、版本台账与操作日志保留。 */
  restore(doc: StudioDoc, snapshot: string): StudioDoc {
    const parsed = JSON.parse(snapshot) as Partial<StudioDoc>
    return {
      ...doc,
      idea: parsed.idea ?? doc.idea,
      story: parsed.story ?? doc.story,
      cast: parsed.cast ?? doc.cast,
      plot: parsed.plot ?? doc.plot,
      statuses: parsed.statuses ?? doc.statuses,
      episodes: parsed.episodes ?? doc.episodes,
      scenes: parsed.scenes ?? doc.scenes,
      reviews: parsed.reviews ?? doc.reviews,
    }
  },
}
