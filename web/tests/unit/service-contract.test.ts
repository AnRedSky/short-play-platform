import { afterAll, describe, expect, it, vi } from 'vitest'

/**
 * B-14 service 契约。
 *
 * 每个 service 函数都在 mock 与 real 两条分支上各调用一次：
 * - 请求断言记录 HTTP method / path / query / 必要 header；
 * - 响应断言由同一个 assertResult 执行，页面形状不因数据源而变；
 * - 汇总后的结构签名写入 snapshot，任何函数漏测或路径漂移都会失败。
 */

type Mode = 'mock' | 'real'
type Fn = (...args: unknown[]) => Promise<unknown>
type ServiceBag = Record<string, Record<string, Fn>>

interface RequestExpectation {
  method: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  path: string
  headers?: string[]
}

interface ContractSpec {
  name: string
  invoke: (services: ServiceBag, mode: Mode) => Promise<unknown>
  mock: RequestExpectation
  real: RequestExpectation
  kind: 'page' | 'array' | 'object'
  /** 页面实际消费的行字段；mock 与 real 都必须提供。 */
  rowKeys?: string[]
  /** 覆盖 real 分支的 envelope.data。 */
  realData?: unknown
  /** 只有 mock 传输层提供的能力：真实模式必须显式拒绝。 */
  mockOnly?: boolean
  /** 只有真实后端提供的能力（如文件上传）：演示模式必须显式拒绝而不是伪造成功。 */
  realOnly?: boolean
}

interface RecordedCall {
  method: string
  path: string
  body?: string
  headers: Headers
}

const PROJECT_CODE = 'SP-26031'
const PROJECT_RECORD = '5a7f41e2-8b3c-4c1e-9d2a-1b6c7e8f9012'
const TASK_RECORD = '0f1e2d3c-4b5a-6978-8c9d-0a1b2c3d4e5f'

function request(
  method: RequestExpectation['method'],
  path: string,
  headers?: string[],
): RequestExpectation {
  return { method, path, headers }
}

/** mock 分支保留业务码，real 分支必须换成后端 record_id。 */
function projectPath(
  suffix: string,
  method: RequestExpectation['method'] = 'GET',
): { mock: RequestExpectation; real: RequestExpectation } {
  return {
    mock: request(method, `/projects/${PROJECT_CODE}${suffix}`),
    real: request(method, `/projects/${PROJECT_RECORD}${suffix}`),
  }
}

const specs: ContractSpec[] = [
  {
    name: 'dev.resetMock',
    invoke: (s) => s.dev.resetMock(),
    mock: request('POST', '/mock/reset'),
    real: request('POST', '/mock/reset'),
    kind: 'object',
    mockOnly: true,
  },
  {
    name: 'access.identities',
    invoke: (s) => s.access.identities(),
    mock: request('GET', '/identities'),
    real: request('GET', '/identities'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'analytics.get',
    invoke: (s) => s.analytics.get('enterprise'),
    mock: request('GET', '/analytics/enterprise'),
    real: request('GET', '/analytics/enterprise'),
    kind: 'object',
  },
  {
    name: 'assets.catalog',
    invoke: (s) => s.assets.catalog(),
    mock: request('GET', '/assets/catalog'),
    real: request('GET', '/assets/catalog'),
    kind: 'object',
    realOnly: true,
  },
  {
    name: 'assets.list',
    invoke: (s) => s.assets.list(PROJECT_CODE, 5),
    mock: request('GET', `/assets?project=${PROJECT_CODE}&limit=5`),
    real: request('GET', `/projects/${PROJECT_RECORD}/assets?page_size=5`),
    kind: 'page',
    rowKeys: ['id', 'name', 'qc', 'status'],
  },
  {
    name: 'assets.upload',
    invoke: (s) =>
      s.assets.upload(
        PROJECT_CODE,
        new File([new Uint8Array([1, 2, 3])], 'episode-2.mp4', { type: 'video/mp4' }),
        { title: '第 2 集成片', episodeNumber: 2 },
      ),
    mock: request('POST', `/projects/${PROJECT_CODE}/assets`),
    real: request('POST', `/projects/${PROJECT_RECORD}/assets`),
    kind: 'object',
    realOnly: true,
  },
  {
    name: 'assets.references',
    invoke: (s) => s.assets.references('A-1201'),
    mock: request('GET', '/assets/A-1201/references'),
    real: request('GET', '/assets/A-1201/references'),
    kind: 'array',
    rowKeys: ['project', 'object', 'kind'],
    realData: [{ project: 'SP-26031', object: 'SH-26031-E17-04', kind: '镜头参考', status: '执行中' }],
  },
  {
    name: 'creation.createBrief',
    invoke: (s) => s.creation.createBrief({
      project: PROJECT_CODE,
      genre: '悬疑 / 都市',
      audience: '25–40 岁女性',
      style: '冷灰低饱和 · 手持近景',
      constraints: '不出现真实品牌',
      note: 'contract brief',
      mode: '自由描述',
    }),
    mock: request('POST', '/briefs'),
    real: request('POST', '/briefs'),
    kind: 'object',
  },
  {
    name: 'creation.generateCreativePlans',
    invoke: (s) => s.creation.generateCreativePlans({
      project: PROJECT_CODE,
      idea: 'contract idea',
      mode: '自由描述',
      count: 3,
    }),
    mock: request('POST', '/creative-plans/generate'),
    real: request('POST', '/creative-plans/generate'),
    kind: 'array',
    rowKeys: ['id', 'title', 'chosen'],
    realData: [{ id: 'CP-contract-1', title: 'contract plan', chosen: false }],
  },
  {
    name: 'creation.selectCreativePlan',
    invoke: (s) => s.creation.selectCreativePlan('CP-26031-B', PROJECT_CODE),
    mock: request('POST', '/creative-plans/CP-26031-B/select'),
    real: request('POST', '/creative-plans/CP-26031-B/select'),
    kind: 'object',
  },
  {
    name: 'creation.createCharacter',
    invoke: (s) => s.creation.createCharacter({
      project: PROJECT_CODE,
      name: '契约人物',
      role: '配角',
      age: '28',
      look: '短发、深色外套',
      costume: '雨衣',
      goal: '找出真相',
      status: '草稿',
      refs: 0,
      version: 'v1',
      reuse: '待定',
    }),
    mock: request('POST', `/projects/${PROJECT_CODE}/characters`),
    real: request('POST', `/projects/${PROJECT_RECORD}/characters`),
    kind: 'object',
    realData: {
      id: '0f1e2d3c-4b5a-6978-8c9d-0a1b2c3d4e5f',
      project_id: PROJECT_RECORD,
      name: '契约人物',
      role: '配角',
      age: '28',
      appearance: '短发、深色外套',
      costume: '雨衣',
      goal: '找出真相',
      status: '草稿',
      version_count: 1,
    },
  },
  {
    name: 'creation.deleteCharacter',
    invoke: (s) => s.creation.deleteCharacter('CH-01'),
    mock: request('DELETE', '/characters/CH-01'),
    real: request('DELETE', '/characters/CH-01'),
    kind: 'object',
  },
  {
    name: 'creation.addCharacterVersion',
    invoke: (s) => s.creation.addCharacterVersion('CH-02', { appearance: '深灰风衣', prompt: '短发 · 深灰风衣' }),
    mock: request('POST', '/characters/CH-02/versions'),
    real: request('POST', '/characters/CH-02/versions'),
    kind: 'object',
  },
  {
    name: 'creation.createBlankScript',
    invoke: (s) => s.creation.createBlankScript({
      project: PROJECT_CODE,
      source: { kind: 'manual', label: '自主编写' },
      note: 'contract blank script',
    }),
    mock: request('POST', '/scripts/blank'),
    real: request('POST', '/scripts/blank'),
    kind: 'object',
  },
  {
    name: 'creation.reviewScript',
    invoke: (s) => s.creation.reviewScript('SCR-26031-V4', { result: '通过' }),
    mock: request('POST', '/scripts/SCR-26031-V4/review'),
    real: request('POST', '/scripts/SCR-26031-V4/review'),
    kind: 'object',
  },
  {
    name: 'director.shots',
    invoke: (s) => s.director.shots(PROJECT_CODE, 5),
    mock: request('GET', `/projects/${PROJECT_CODE}/shots?limit=5`),
    real: request('GET', `/projects/${PROJECT_RECORD}/shots?limit=5`),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'director.createTask',
    invoke: (s) => s.director.createTask({ project: PROJECT_CODE, kind: '视频生成' }),
    mock: request('POST', `/projects/${PROJECT_CODE}/generation/tasks`, ['Idempotency-Key']),
    real: request('POST', `/projects/${PROJECT_RECORD}/generation/tasks`, ['Idempotency-Key']),
    kind: 'object',
  },
  {
    name: 'director.freezePlan',
    invoke: (s) => s.director.freezePlan('plan-1'),
    mock: request('POST', '/storyboards/plan-1/freeze'),
    real: request('POST', '/storyboards/plan-1/freeze'),
    kind: 'object',
    // 演示种子里的计划版本全部已固化，固化动作只在真实后端可用。
    realOnly: true,
  },
  {
    name: 'director.clonePlanVersion',
    invoke: (s) => s.director.clonePlanVersion('PP-26031-V3'),
    mock: request('POST', '/storyboards/PP-26031-V3/versions'),
    real: request('POST', '/storyboards/PP-26031-V3/versions'),
    kind: 'object',
  },
  {
    name: 'director.diffPlan',
    invoke: (s) => s.director.diffPlan('PP-26031-V3', 'PP-26031-V2'),
    mock: request('GET', '/storyboards/PP-26031-V3/diff?base=PP-26031-V2'),
    real: request('GET', '/storyboards/PP-26031-V3/diff?base=PP-26031-V2'),
    kind: 'object',
    // 演示种子的计划是历史快照，没有同集多版本镜头明细，对比只在真实后端可用。
    realOnly: true,
  },
  {
    name: 'director.backfillContracts',
    invoke: (s) => s.director.backfillContracts('PP-26031-V3'),
    mock: request('POST', '/storyboards/PP-26031-V3/contracts/backfill'),
    real: request('POST', '/storyboards/PP-26031-V3/contracts/backfill'),
    kind: 'object',
    // 演示数据没有镜头级契约台账，补齐只在真实后端可用。
    realOnly: true,
  },
  {
    name: 'director.requestUnfreeze',
    invoke: (s) => s.director.requestUnfreeze('PP-26031-V3', '第 1 镜机位需要调整'),
    mock: request('POST', '/storyboards/PP-26031-V3/unfreeze-requests'),
    real: request('POST', '/storyboards/PP-26031-V3/unfreeze-requests'),
    kind: 'object',
    realOnly: true,
  },
  {
    name: 'director.decideUnfreeze',
    invoke: (s) => s.director.decideUnfreeze('unfreeze-1', true, '同意'),
    mock: request('POST', '/storyboard-unfreeze-requests/unfreeze-1/decision'),
    real: request('POST', '/storyboard-unfreeze-requests/unfreeze-1/decision'),
    kind: 'object',
    realOnly: true,
  },
  {
    name: 'ops.overview',
    invoke: (s) => s.ops.overview(),
    mock: request('GET', '/ops/overview'),
    real: request('GET', '/ops/overview'),
    kind: 'object',
  },
  {
    name: 'ops.config',
    invoke: (s) => s.ops.config(),
    mock: request('GET', '/ops/config'),
    real: request('GET', '/ops/config'),
    kind: 'object',
  },
  {
    name: 'orgs.enterprise',
    invoke: (s) => s.orgs.enterprise(),
    mock: request('GET', '/orgs/enterprise'),
    real: request('GET', '/orgs/enterprise'),
    kind: 'object',
  },
  {
    name: 'orgs.departments',
    invoke: (s) => s.orgs.departments(),
    mock: request('GET', '/departments'),
    real: request('GET', '/organizations/departments'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'orgs.users',
    invoke: (s) => s.orgs.users(),
    mock: request('GET', '/users'),
    real: request('GET', '/users'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'post.timelines',
    invoke: (s) => s.post.timelines(PROJECT_CODE, 5),
    mock: request('GET', `/timelines?project=${PROJECT_CODE}&limit=5`),
    real: request('GET', `/projects/${PROJECT_RECORD}/timelines?page_size=5`),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'post.tracks',
    invoke: (s) => s.post.tracks(),
    mock: request('GET', '/tracks'),
    real: request('GET', '/tracks'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'post.episodes',
    invoke: (s) => s.post.episodes(PROJECT_CODE, 5),
    mock: request('GET', `/episodes?project=${PROJECT_CODE}&limit=5`),
    real: request('GET', `/projects/${PROJECT_RECORD}/episodes?page_size=5`),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'post.outputEpisode',
    invoke: (s) =>
      s.post.outputEpisode(PROJECT_CODE, '1', {
        timelineId: '7c1d2e3f-4a5b-6c7d-8e9f-0a1b2c3d4e5f',
        assetId: '8d2e3f40-5b6c-7d8e-9f0a-1b2c3d4e5f60',
        note: '契约输出',
      }),
    mock: request('POST', `/projects/${PROJECT_CODE}/episodes/1/outputs`),
    real: request('POST', `/projects/${PROJECT_RECORD}/episodes/1/outputs`),
    kind: 'object',
  },
  {
    name: 'post.outputEpisodes',
    invoke: (s) => s.post.outputEpisodes(PROJECT_CODE, ['1', '2']),
    mock: request('POST', `/projects/${PROJECT_CODE}/episodes/outputs/batch`),
    real: request('POST', `/projects/${PROJECT_RECORD}/episodes/outputs/batch`),
    kind: 'object',
    realData: { requested: 2, created: 1, failed: [{ episode_number: 2, code: 'CONFLICT' }] },
  },
  {
    name: 'post.rebuildTimeline',
    invoke: (s) => s.post.rebuildTimeline('TL-26031-E16-V3', PROJECT_CODE),
    mock: request('POST', '/timelines/TL-26031-E16-V3/rebuild'),
    real: request('POST', '/timelines/TL-26031-E16-V3/rebuild'),
    kind: 'object',
  },
  {
    name: 'post.runQuality',
    invoke: (s) => s.post.runQuality({ project: PROJECT_CODE, level: '单集级' }),
    mock: request('POST', `/projects/${PROJECT_CODE}/quality/runs`),
    real: request('POST', `/projects/${PROJECT_RECORD}/quality/runs`),
    kind: 'object',
  },
  {
    name: 'post.reviews',
    invoke: (s) => s.post.reviews(PROJECT_CODE),
    mock: request('GET', `/reviews?project=${PROJECT_CODE}`),
    real: request('GET', `/projects/${PROJECT_RECORD}/reviews`),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'post.createReview',
    invoke: (s) => s.post.createReview({ project: PROJECT_CODE, result: '通过' }),
    mock: request('POST', '/reviews'),
    real: request('POST', `/projects/${PROJECT_RECORD}/reviews`),
    kind: 'object',
  },
  {
    name: 'post.deliveries',
    invoke: (s) => s.post.deliveries(),
    mock: request('GET', '/deliveries'),
    real: request('GET', '/deliveries'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'post.deliveryChecklist',
    invoke: (s) => s.post.deliveryChecklist(PROJECT_CODE),
    mock: request('GET', '/delivery-checklist'),
    real: request('GET', `/projects/${PROJECT_RECORD}/delivery-checklist`),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'post.createDelivery',
    invoke: (s) => s.post.createDelivery({ project: PROJECT_CODE }),
    mock: request('POST', '/deliveries'),
    real: request('POST', `/projects/${PROJECT_RECORD}/deliveries`),
    kind: 'object',
  },
  {
    name: 'projects.list',
    invoke: (s) => s.projects.list({ limit: 5 }),
    mock: request('GET', '/projects?limit=5'),
    real: request('GET', '/projects?limit=5'),
    kind: 'page',
    rowKeys: ['id', 'name'],
  },
  {
    name: 'projects.create',
    invoke: (s) => s.projects.create({ name: 'contract project' }),
    mock: request('POST', '/projects'),
    real: request('POST', '/projects'),
    kind: 'object',
  },
  {
    name: 'projects.update',
    invoke: (s) => s.projects.update(PROJECT_CODE, { name: 'contract project' }),
    mock: request('PATCH', `/projects/${PROJECT_CODE}`),
    real: request('PATCH', `/projects/${PROJECT_RECORD}`),
    kind: 'object',
  },
  {
    name: 'projects.summary',
    invoke: (s) => s.projects.summary(PROJECT_CODE),
    ...projectPath('/summary'),
    kind: 'object',
  },
  {
    name: 'projects.workflow',
    invoke: (s) => s.projects.workflow(PROJECT_CODE),
    ...projectPath('/workflow'),
    kind: 'object',
  },
  {
    name: 'projects.transition',
    invoke: (s) => s.projects.transition(PROJECT_CODE, 'terminate', 'contract'),
    ...projectPath('/transitions', 'POST'),
    kind: 'object',
  },
  {
    name: 'projects.departments',
    invoke: (s) => s.projects.departments(),
    mock: request('GET', '/departments'),
    real: request('GET', '/organizations/departments'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'projects.users',
    invoke: (s) => s.projects.users(),
    mock: request('GET', '/users'),
    real: request('GET', '/users'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'quality.reports',
    invoke: (s) => s.quality.reports(5),
    mock: request('GET', '/quality-reports?limit=5'),
    real: request('GET', '/quality-reports?page=1&page_size=5'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'quality.issues',
    invoke: (s) => s.quality.issues(),
    mock: request('GET', '/quality-issues'),
    real: request('GET', '/quality-issues?page=1&page_size=100'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'quality.levels',
    invoke: (s) => s.quality.levels(),
    mock: request('GET', '/quality-levels'),
    real: request('GET', '/quality-levels'),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'quality.run',
    invoke: (s) => s.quality.run({ project: PROJECT_CODE, level: '单集级' }),
    mock: request('POST', `/projects/${PROJECT_CODE}/quality/runs`),
    real: request('POST', `/projects/${PROJECT_RECORD}/quality/runs`),
    kind: 'object',
  },
  {
    name: 'quality.acceptReport',
    invoke: (s) => s.quality.acceptReport('QR-26031-E17-03', { note: '已核对问题项' }),
    mock: request('POST', '/quality-reports/QR-26031-E17-03/accept'),
    real: request('POST', '/quality-reports/QR-26031-E17-03/accept'),
    kind: 'object',
  },
  {
    name: 'quality.createRework',
    invoke: (s) => s.quality.createRework({ project: PROJECT_CODE, target: 'SH-26031-E17-06', type: '人物不一致' }),
    mock: request('POST', `/projects/${PROJECT_CODE}/quality/reworks`),
    real: request('POST', `/projects/${PROJECT_RECORD}/quality/reworks`),
    kind: 'object',
  },
  {
    name: 'compliance.createRight',
    invoke: (s) =>
      s.compliance.createRight({
        project: PROJECT_CODE,
        subject: '契约授权',
        type: '生成内容',
        owner: '平台生成',
        proof: '授权书 CT-002',
      }),
    mock: request('POST', '/rights'),
    real: request('POST', '/rights'),
    kind: 'object',
  },
  {
    name: 'costs.updateProjectBudget',
    invoke: (s) => s.costs.updateProjectBudget(PROJECT_CODE, { total: 20000, reason: '追加预算' }),
    mock: request('PATCH', `/projects/${PROJECT_CODE}/budget`),
    real: request('PATCH', `/projects/${PROJECT_RECORD}/budget`),
    kind: 'object',
  },
  {
    name: 'audio.voiceProfiles',
    invoke: (s) => s.audio.voiceProfiles(PROJECT_CODE, 5),
    mock: request('GET', `/voice-profiles?project=${PROJECT_CODE}&limit=5`),
    real: request('GET', `/voice-profiles?project=${PROJECT_RECORD}&limit=5`),
    kind: 'page',
    rowKeys: ['id', 'char', 'status'],
  },
  {
    name: 'audio.createVoiceProfile',
    invoke: (s) =>
      s.audio.createVoiceProfile({
        project: PROJECT_CODE,
        char: '契约音色',
        lang: '普通话',
        timbre: '低沉男声',
        validUntil: '2028-12-31',
        rights: '授权书 CT-001',
      }),
    mock: request('POST', '/voice-profiles'),
    real: request('POST', '/voice-profiles'),
    kind: 'object',
  },
  {
    name: 'audio.updateVoiceProfile',
    invoke: (s) => s.audio.updateVoiceProfile('VO-01', { rights: '续签', validUntil: '2028-12-31' }),
    mock: request('PATCH', '/voice-profiles/VO-01'),
    real: request('PATCH', '/voice-profiles/VO-01'),
    kind: 'object',
  },
  {
    name: 'audio.audioAssets',
    invoke: (s) => s.audio.audioAssets(PROJECT_CODE, 5),
    mock: request('GET', `/audio-assets?project=${PROJECT_CODE}&limit=5`),
    real: request('GET', `/audio-assets?project=${PROJECT_RECORD}&limit=5`),
    kind: 'page',
    rowKeys: ['id', 'type', 'status'],
  },
  {
    name: 'audio.createAudioAsset',
    invoke: (s) =>
      s.audio.createAudioAsset({
        project: PROJECT_CODE,
        type: '配乐',
        name: '契约配乐',
        source: '版权曲库',
        validUntil: '2028-12-31',
        rights: '曲库授权',
      }),
    mock: request('POST', '/audio-assets'),
    real: request('POST', '/audio-assets'),
    kind: 'object',
  },
  {
    name: 'audio.updateAudioAsset',
    invoke: (s) =>
      s.audio.updateAudioAsset('AU-26031-BGM-07', { rights: '续签', validUntil: '2028-12-31' }),
    mock: request('PATCH', '/audio-assets/AU-26031-BGM-07'),
    real: request('PATCH', '/audio-assets/AU-26031-BGM-07'),
    kind: 'object',
  },
  {
    name: 'audio.subtitles',
    invoke: (s) => s.audio.subtitles(PROJECT_CODE, 5),
    mock: request('GET', `/subtitles?project=${PROJECT_CODE}&limit=5`),
    real: request('GET', `/subtitles?project=${PROJECT_RECORD}&limit=5`),
    kind: 'page',
    rowKeys: ['id', 'ep', 'version'],
  },
  {
    name: 'spec.list',
    // 规格页取数：演示端点 `/shots` 在服务层改写成项目级真实路径，两种模式同一目标。
    invoke: (s) => s.spec.list('/shots', { project: PROJECT_CODE, limit: 5 }),
    mock: request('GET', `/projects/${PROJECT_CODE}/shots?limit=5`),
    real: request('GET', `/projects/${PROJECT_RECORD}/shots?limit=5`),
    kind: 'page',
  },
  {
    name: 'video.tasks',
    invoke: (s) => s.video.tasks(PROJECT_CODE, 5),
    mock: request('GET', `/projects/${PROJECT_CODE}/generation/tasks?page=1&page_size=5`),
    real: request('GET', `/projects/${PROJECT_RECORD}/generation/tasks?page=1&page_size=5`),
    kind: 'page',
    rowKeys: ['id', 'status', 'kind'],
  },
  {
    name: 'video.attempts',
    invoke: (s, mode) => s.video.attempts(mode === 'mock' ? 'T-8842' : TASK_RECORD),
    mock: request('GET', '/generation/tasks/T-8842'),
    real: request('GET', `/generation/tasks/${TASK_RECORD}`),
    kind: 'array',
    rowKeys: ['id', 'n', 'status', 'fail'],
    realData: {
      id: TASK_RECORD,
      attempts: [
        {
          attempt_number: 1,
          status: 'running',
          error_code: null,
          started_at: '2026-11-26T02:00:00Z',
          finished_at: null,
        },
      ],
    },
  },
  {
    name: 'video.retry',
    invoke: (s, mode) => s.video.retry(mode === 'mock' ? 'T-8824' : TASK_RECORD),
    mock: request('POST', '/generation/tasks/T-8824/retry'),
    real: request('POST', `/generation/tasks/${TASK_RECORD}/retry`),
    kind: 'object',
  },
  {
    name: 'video.cancel',
    invoke: (s, mode) => s.video.cancel(mode === 'mock' ? 'T-8842' : TASK_RECORD),
    mock: request('POST', '/generation/tasks/T-8842/cancel'),
    real: request('POST', `/generation/tasks/${TASK_RECORD}/cancel`),
    kind: 'object',
  },
  {
    name: 'video.updateTask',
    invoke: (s) => s.video.updateTask(),
    mock: request('POST', '/generation/queue/dispatch'),
    real: request('POST', '/generation/queue/dispatch'),
    kind: 'object',
  },
  {
    name: 'video.createTask',
    invoke: (s) => s.video.createTask({ project: PROJECT_CODE, kind: '视频生成', ep: 1 }),
    mock: request('POST', `/projects/${PROJECT_CODE}/generation/tasks`, ['Idempotency-Key']),
    real: request('POST', `/projects/${PROJECT_RECORD}/generation/tasks`, ['Idempotency-Key']),
    kind: 'object',
    realData: {
      id: TASK_RECORD,
      project_id: PROJECT_RECORD,
      capability: 'video_generation',
      provider_code: 'mock',
      model_code: 'mock-video-1',
      status: 'queued',
      attempt_count: 0,
      max_attempts: 3,
      request_payload: { parameters: { episode_number: 1 } },
      result_payload: {},
    },
  },
  {
    name: 'workspace.home',
    invoke: (s) => s.workspace.home(),
    mock: request('GET', '/workspace/home'),
    real: request('GET', '/workspace/home'),
    kind: 'object',
  },
  {
    name: 'workspace.costSummary',
    invoke: (s) => s.workspace.costSummary(),
    mock: request('GET', '/costs/summary'),
    real: request('GET', '/costs/summary'),
    kind: 'object',
  },
  {
    name: 'workspace.notifications',
    invoke: (s) => s.workspace.notifications(5, PROJECT_CODE),
    mock: request('GET', `/notifications?limit=5&project=${PROJECT_CODE}`),
    real: request('GET', `/notifications?limit=5&project=${PROJECT_CODE}`),
    kind: 'page',
    rowKeys: ['id'],
  },
  {
    name: 'workspace.markNotificationRead',
    invoke: (s) => s.workspace.markNotificationRead('N-4412'),
    mock: request('POST', '/notifications/N-4412/read'),
    real: request('POST', '/notifications/N-4412/read'),
    kind: 'object',
  },
  {
    name: 'workspace.markAllNotificationsRead',
    invoke: (s) => s.workspace.markAllNotificationsRead(),
    mock: request('POST', '/notifications/read-all'),
    real: request('POST', '/notifications/read-all'),
    kind: 'object',
  },
  {
    name: 'workspace.createTask',
    invoke: (s) => s.workspace.createTask({ project: PROJECT_CODE, kind: '视频生成' }),
    mock: request('POST', `/projects/${PROJECT_CODE}/generation/tasks`, ['Idempotency-Key']),
    real: request('POST', `/projects/${PROJECT_RECORD}/generation/tasks`, ['Idempotency-Key']),
    kind: 'object',
  },
]

async function loadServices(mode: Mode) {
  vi.resetModules()
  vi.stubEnv('VITE_DATA_MODE', mode)
  const api = await import('../../src/api')
  const mockServer = await import('../../src/mock/server')
  const registry = await import('../../src/services/projects/registry')
  const services = {
    access: (await import('../../src/services/access')).accessApi,
    analytics: (await import('../../src/services/analytics')).analyticsApi,
    assets: (await import('../../src/services/assets')).assetApi,
    audio: (await import('../../src/services/audio')).audioApi,
    compliance: (await import('../../src/services/compliance')).complianceApi,
    costs: (await import('../../src/services/costs')).costsApi,
    creation: (await import('../../src/services/creation')).creationApi,
    dev: (await import('../../src/services/dev')).devApi,
    director: (await import('../../src/services/director')).directorApi,
    ops: (await import('../../src/services/ops')).opsApi,
    orgs: (await import('../../src/services/orgs')).orgApi,
    post: (await import('../../src/services/post')).postApi,
    projects: (await import('../../src/services/projects')).projectApi,
    quality: (await import('../../src/services/quality')).qualityApi,
    spec: (await import('../../src/services/spec')).specApi,
    video: (await import('../../src/services/video')).videoApi,
    workspace: (await import('../../src/services/workspace')).workspaceApi,
  } as unknown as ServiceBag
  registry.clearProjectRefs()
  registry.rememberProject({ id: PROJECT_CODE, record_id: PROJECT_RECORD })
  return { api, mockServer, services }
}

function realDataFor(spec: ContractSpec): unknown {
  if (spec.realData !== undefined) return spec.realData
  const row = {
    id: `contract-${spec.name}`,
    name: 'contract row',
    status: 'draft',
    record_id: PROJECT_RECORD,
  }
  if (spec.kind === 'page') return [row]
  if (spec.kind === 'array') return [row]
  return {}
}

function realEnvelope(spec: ContractSpec) {
  const data = realDataFor(spec)
  if (spec.kind === 'page') {
    return { data, meta: { page: 1, page_size: 5, total: Array.isArray(data) ? data.length : 0 } }
  }
  return { data }
}

function assertResult(spec: ContractSpec, result: unknown) {
  if (spec.kind === 'page') {
    expect(result).toMatchObject({
      rows: expect.any(Array),
      total: expect.any(Number),
      page: expect.any(Number),
      page_size: expect.any(Number),
    })
    const rows = (result as { rows: Record<string, unknown>[] }).rows
    for (const key of spec.rowKeys ?? []) {
      for (const row of rows) expect(row).toHaveProperty(key)
    }
    return
  }
  if (spec.kind === 'array') {
    expect(Array.isArray(result)).toBe(true)
    for (const key of spec.rowKeys ?? []) {
      for (const row of result as Record<string, unknown>[]) expect(row).toHaveProperty(key)
    }
    return
  }
  expect(result).toBeTruthy()
  expect(typeof result).toBe('object')
  for (const key of spec.rowKeys ?? []) {
    expect(result as Record<string, unknown>).toHaveProperty(key)
  }
  expect(Array.isArray(result)).toBe(false)
}

function contractShape(spec: ContractSpec, result: unknown) {
  if (spec.kind === 'page') {
    const rows = (result as { rows: Record<string, unknown>[] }).rows
    return {
      kind: 'page',
      envelope: ['rows', 'total', 'page', 'page_size'],
      row: (spec.rowKeys ?? []).map((key) => [key, typeof rows[0]?.[key]]),
    }
  }
  if (spec.kind === 'array') {
    const rows = result as Record<string, unknown>[]
    return {
      kind: 'array',
      row: (spec.rowKeys ?? []).map((key) => [key, typeof rows[0]?.[key]]),
    }
  }
  return { kind: 'object' }
}

function assertRequest(expected: RequestExpectation, call: RecordedCall | undefined) {
  expect(call, 'service must issue exactly one HTTP request').toBeTruthy()
  expect(call?.method).toBe(expected.method)
  expect(call?.path).toBe(expected.path)
  for (const header of expected.headers ?? []) {
    expect(call?.headers.has(header)).toBe(true)
  }
}

async function exercise(mode: Mode) {
  const { api, mockServer, services } = await loadServices(mode)
  const calls: RecordedCall[] = []
  const shapes: Record<string, unknown> = {}
  let currentName = ''

  if (mode === 'mock') {
    api.configureApiMock(async (path: string, init: RequestInit) => {
      calls.push({
        method: init.method ?? 'GET',
        path,
        body: typeof init.body === 'string' ? init.body : undefined,
        headers: new Headers(init.headers),
      })
      return mockServer.handleMock(path, init)
    })
  } else {
    api.configureApiMock(undefined)
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = new URL(String(input), 'http://contract.local')
        calls.push({
          method: init?.method ?? 'GET',
          path: `${url.pathname.replace(/^\/api\/v1/, '')}${url.search}`,
          body: typeof init?.body === 'string' ? init.body : undefined,
          headers: new Headers(init?.headers),
        })
        const current = specs.find((item) => item.name === currentName)
        return new Response(JSON.stringify(realEnvelope(current ?? specs[0])), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }),
    )
  }

  for (const spec of specs) {
    currentName = spec.name
    calls.length = 0
    if (spec.mockOnly && mode === 'real') {
      await expect(async () => spec.invoke(services, mode)).rejects.toThrow()
      shapes[spec.name] = { kind: 'mock-only' }
      continue
    }
    if (spec.realOnly && mode === 'mock') {
      await expect(async () => spec.invoke(services, mode)).rejects.toThrow()
      shapes[spec.name] = { kind: 'real-only' }
      continue
    }
    const result = await spec.invoke(services, mode)
    assertRequest(mode === 'mock' ? spec.mock : spec.real, calls[0])
    assertResult(spec, result)
    shapes[spec.name] = spec.mockOnly
      ? { kind: 'mock-only' }
      : spec.realOnly
        ? { kind: 'real-only' }
        : contractShape(spec, result)
  }
  api.configureApiMock(undefined)
  const covered = Object.keys(shapes).sort()
  const methods = Object.entries(services)
    .flatMap(([domain, api]) => Object.keys(api).map((method) => `${domain}.${method}`))
    .sort()
  expect(covered, 'every exported service function must have a contract spec').toEqual(methods)
  return shapes
}

afterAll(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe('B-14 service contract', () => {
  it('runs every service function against mock and real with shared assertions', async () => {
    const mockShapes = await exercise('mock')
    const realShapes = await exercise('real')

    expect(Object.keys(mockShapes).sort()).toEqual(specs.map((spec) => spec.name).sort())
    expect(realShapes).toEqual(mockShapes)
    expect(mockShapes).toMatchSnapshot('service shapes')
  }, 15_000)

  it('marks a notification read with the POST route used by the inbox dialog', async () => {
    const { api, mockServer } = await loadServices('mock')
    api.configureApiMock(mockServer.handleMock)
    const result = await api.apiRequest<{ data: { id: string; unread: boolean } }>(
      '/notifications/N-4412/read',
      { method: 'POST' },
    )
    expect(result.data).toMatchObject({ id: 'N-4412', unread: false })
  })
})

