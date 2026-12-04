<template>
  <section class="page">
    <PageHeader kicker="POST / EPISODES" title="分集成片" desc="每集成片独立质检与输出；分集状态汇总为整剧交付条件。">
      <HeadActions>
        <button class="btn" @click="$router.push('/post/timeline')">时间线</button>
        <button class="btn primary" :disabled="!session.can('post.write')" :title="session.can('post.write') ? undefined : permissionHint('post.write')" @click="outputAll">批量输出</button>
      </HeadActions>
    </PageHeader>

    <!-- 缺权限时按钮留着但灰着，这里说明缺什么、谁能给、去哪儿给。 -->
    <p v-if="deniedHint" class="perm-note" role="note">{{ deniedHint }}</p>
    <!-- 质检要项目在「质量检测中」才收报告，页内每个质检入口都受这一条约束，先说在前面。 -->
    <div v-if="stageBlock" class="perm-note perm-note-action" role="note">
      <span>{{ stageBlock }}</span>
      <button class="btn small" @click="$router.push('/projects/lifecycle')">打开生命周期与状态机</button>
    </div>

    <StatCards :items="[
      { label: '分集数', value: episodes.length },
      { label: '已通过质检', value: episodes.filter(e => e.qc === 'PASS').length },
      // 待输出按是否已有成片输出来数：此前按内容状态比「已输出」，永远数成全部。
      { label: '待输出', value: episodes.filter(e => !e.outputId).length },
      { label: '成片时长合计', value: durationText, hint: durationHint },
    ]" />

    <!-- 三列数字各有来源与版本口径，破折号表示「还没有这项内容」而不是零，写在表前免得让人猜。 -->
    <p class="table-note" role="note">
      场次按该集最新剧本版本统计，镜头按最新分镜版本统计，时长按时间线里最靠后的片段终点统计；
      还没有对应内容的集显示「—」，那不是零，是这一项还没做。质检取该集最新一份单集级报告，
      一集都没跑过才显示「未开始」。「已完成」指本集已经出了成片；上游步骤是不是齐备看七步进度，
      不足 7 / 7 说明这条成片不是沿当前步骤链走出来的，补齐或缺哪几步见行内详情。
    </p>

    <div style="margin-top: 18px">
      <DataTable
        :columns="columns"
        :rows="episodes"
        row-key="id"
        wide
        clickable
        :empty-title="emptyCopy.title"
        :empty-hint="emptyCopy.hint"
        :error="loadError"
        @retry="load"
        @row-click="open"
      >
        <template #actions="{ row }">
            <button class="link-btn" @click="render(row)" :disabled="!session.can('post.write')" :title="session.can('post.write') ? undefined : permissionHint('post.write')">渲染成片</button>
          <button class="link-btn" @click="makeCovers(row)" :disabled="!session.can('post.write')" :title="session.can('post.write') ? undefined : permissionHint('post.write')">生成封面</button>
          <button class="link-btn" @click="output(row)">输出</button>
          <button class="link-btn" @click="qc(row)" :disabled="Boolean(stageBlock)" :title="stageBlock || undefined">质检</button>
          <button class="link-btn" @click="openTimeline(row)">时间线</button>
          <button class="link-btn" @click="open(row)">详情</button>
        </template>
      </DataTable>
    </div>

    <AppDrawer
      :open="panel.isOpen.value"
      :title="activeEpisode ? `第 ${activeEpisode.no} 集 · ${activeEpisode.title}` : '分集成片详情'"
      :subtitle="activeEpisode?.state || '未找到该分集'"
      @close="panel.close"
    >
      <div v-if="activeEpisode" style="display: grid; gap: 12px">
        <div class="act-bar">
          <button class="btn primary" @click="render(activeEpisode)">渲染成片</button>
          <button class="btn primary" @click="output(activeEpisode)">输出成片</button>
          <button class="btn" @click="qc(activeEpisode)" :disabled="Boolean(stageBlock)" :title="stageBlock || undefined">提交质检</button>
          <button class="btn" @click="makeCovers(activeEpisode)">生成封面</button>
          <button class="btn" @click="makeProjectCovers">生成整剧封面</button>
          <button class="btn" @click="openTimeline(activeEpisode)">查看时间线</button>
          <button
            class="btn"
            :disabled="!canRename"
            :title="canRename ? undefined : permissionHint('creation.write')"
            @click="rename(activeEpisode)"
          >改片名</button>
        </div>
        <dl class="kv-lite">
          <dt>项目 / 集</dt><dd>{{ projectStore.currentId }} · 第 {{ activeEpisode.no }} 集</dd>
          <dt>标题</dt><dd>{{ activeEpisode.title }}</dd>
          <dt>场次 / 镜头</dt><dd>{{ activeEpisode.scenes }} 场 / {{ activeEpisode.shots }} 镜</dd>
          <dt>时长</dt><dd>{{ activeEpisode.duration }}</dd>
          <dt>时间线</dt><dd>{{ timelineFor(activeEpisode)?.version || activeEpisode.timeline || '未关联' }}</dd>
          <dt>质检</dt><dd>{{ qualityResultLabel(activeEpisode.qc) }}<span v-if="activeEpisode.qcAt" class="muted"> · {{ activeEpisode.qcAt }} 的报告</span></dd>
          <dt>制作状态</dt><dd>{{ activeEpisode.state }}<span v-if="activeEpisode.progress" class="muted"> · 七步中 {{ activeEpisode.progress }} 步有据</span></dd>
          <dt v-if="gapText">未齐步骤</dt><dd v-if="gapText">{{ gapText }}</dd>
          <dt>内容状态</dt><dd>{{ activeEpisode.contentStatus }}</dd>
          <dt>封面</dt><dd>{{ coverStatusText }}</dd>
          <template v-if="activeOutput">
            <dt>成片记录</dt><dd>{{ activeOutput.id }} · {{ activeOutput.status }}</dd>
            <dt>成片体积</dt><dd>{{ outputSizeText }}</dd>
            <dt>成片校验和</dt><dd class="mono">{{ activeOutput.checksum || '未留存' }}</dd>
            <dt>时间线校验和</dt><dd class="mono">{{ activeOutput.timelineChecksum || '未留存' }}</dd>
            <dt>成片生成</dt><dd>{{ activeOutput.at || '时间未记录' }} · {{ activeOutput.source_text || activeOutput.source || '来源未记录' }}</dd>
          </template>
        </dl>
        <div
          v-if="coverRows.length"
          class="cover-list"
          style="display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 8px"
        >
          <article
            v-for="item in coverRows"
            :key="item.asset"
            class="cover-card"
            style="display: grid; gap: 4px; padding: 8px 10px; border: 1px solid var(--ds-border); border-radius: 8px"
          >
            <strong>{{ item.label }}</strong>
            <span class="muted">{{ item.resolution }}{{ item.size ? ` · ${sizeText(item.size)}` : '' }}</span>
            <span class="mono">{{ item.asset }}</span>
          </article>
        </div>
        <p v-if="activeOutput" class="muted">
          成片校验和按这一集的成片文件计算；交付包校验和按整个压缩包计算，要核包请在交付包详情里比对，两者不相等是正常的。
        </p>
        <div class="notice">
          输出前要求质检通过、时间线无过期片段且项目预算未用尽；已输出分集不会被重复覆盖。
        </div>
      </div>
      <p v-else class="muted">记录不存在：链接中的分集可能已删除，或不属于当前项目。</p>
    </AppDrawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { postApi } from '../../../services/post'
import { assetApi } from '../../../services/assets'
import { useProjectScope } from '../../../composables/useProjectScope'
import { useRoutePanel } from '../../../composables/useRoutePanel'
import {
  batchOutputBlockReason,
  episodeOutputBlockReason,
  findEpisodeTimeline,
  timelineQcBlockReason,
} from '../../../composables/postGate'
import { useSessionStore } from '../../../stores/session'
import { useProjectStore } from '../../../stores/project'
import { useUiStore } from '../../../stores/ui'
import { audioApi } from '../../../services/audio'
import { lipSyncOutputBlockReason } from '../../../composables/audioGate'
import { variantsSummary } from '../../../composables/outputVariants'
import {
  coverResultText,
  groupCoverRows,
  missingCoverText,
} from '../../../composables/coverAssets'
import { permissionHint } from '../../../config/permissions'
import { qualityStageBlockReason } from '../../../composables/qualityGate'
import { qualityResultLabel } from '../../../composables/qualityResult'
import { durationTotals, formatDurationText, timelineDurationMs } from '../../../composables/episodeDuration'
import { episodesEmptyCopy } from '../../../composables/episodeEmpty'
import { describeError } from '../../../api/errors'
import { useRouter } from 'vue-router'
import type { Row } from '../../../services/types.ts'
import PageHeader from '../../../components/ui/PageHeader.vue'
import HeadActions from '../../../components/ui/HeadActions.vue'
import StatCards from '../../../components/ui/StatCards.vue'
import DataTable, { type Column } from '../../../components/ui/DataTable.vue'
import AppDrawer from '../../../components/ui/AppDrawer.vue'

const session = useSessionStore()
/** 本页写操作归后期权限：缺了就说清缺哪一个。 */
const deniedHint = computed(() => (session.can('post.write') ? '' : permissionHint('post.write')))
/** 改片名属创作侧动作：剪辑补建出来的集默认叫「第 N 集」，这里给它起真正的名字。 */
const canRename = computed(() => session.can('creation.write'))
const projectStore = useProjectStore()
const { projectId } = useProjectScope(load)
const ui = useUiStore()
const router = useRouter()
/** 质检阶段门禁：报告只收「质量检测中」的项目，行内与抽屉里的质检入口一起灰掉。 */
const stageBlock = computed(() => qualityStageBlockReason(projectStore.current))

const episodes = ref<Row[]>([])
/** 分集清单读取失败的说明：空白表与读取失败在界面上必须能分辨。 */
const loadError = ref('')
const timelines = ref<Row[]>([])
/** 成片台账：详情里的成片编号、体积与校验和都取自这里。 */
const outputs = ref<Row[]>([])
const covers = ref<Row[]>([])
const panel = useRoutePanel('post-episode')
const activeEpisode = computed(() => episodes.value.find((row) => String(row.id) === panel.activeId.value) ?? null)
/** 当前集最新一条成片：同一集重复输出时后端把新记录排在前面。 */
const activeOutput = computed<Row | null>(() => {
  const episode = Number(activeEpisode.value?.no ?? 0)
  if (!episode) return null
  return outputs.value.find((row) => Number(row.no) === episode) ?? null
})
/** 成片体积：不足一兆按千字节说，避免十几兆以下的片子显示成 0.0 兆。 */
const outputSizeText = computed(() => {
  const bytes = Number(activeOutput.value?.size_bytes ?? 0)
  if (!(bytes > 0)) return '未记录'
  const size = bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} 兆` : `${(bytes / 1024).toFixed(1)} 千字节`
  return `${size}（${bytes} 字节）`
})
/** 封面上报的体积单位是英文字母缩写，与成片体积统一说成中文单位，同页才不打架。 */
function sizeText(size: unknown): string {
  return String(size ?? '')
    .replace(/\bGB\b/g, '吉字节')
    .replace(/\bMB\b/g, '兆')
    .replace(/\bKB\b/g, '千字节')
}

/** 七步里还没齐的步骤：状态写着「已完成」时用它解释「为什么进度不足 7 / 7」。 */
const gapText = computed(() => {
  const steps = (activeEpisode.value?.steps ?? []) as Row[]
  return steps
    .filter((step) => !step.done)
    .map((step) => String(step.name ?? ''))
    .filter(Boolean)
    .join('、')
})

const columns: Column[] = [
  { key: 'no', label: '集' },
  { key: 'title', label: '标题' },
  { key: 'scenes', label: '场次' },
  { key: 'shots', label: '镜头' },
  { key: 'duration', label: '时长' },
  { key: 'timeline', label: '时间线', mono: true, format: (row) => timelineFor(row)?.version || row.timeline || '—' },
  { key: 'qc', label: '质检', pill: true },
  { key: 'state', label: '制作状态', pill: true },
  { key: 'progress', label: '七步进度', nowrap: true },
]

async function load() {
  loadError.value = ''
  try {
    const [episodeRows, timelineRows, stateRows, outputRows] = await Promise.all([
      postApi.episodes(projectId.value),
      postApi.timelines(projectId.value),
      // 制作状态要按七步进度派生，不能拿内容审核状态顶替：已交付项目的分集此前显示「筹备中」。
      postApi.episodeStates(projectId.value),
      // 成片台账：详情里要能核对这一集成片的编号、体积与校验和，不能只给一句「已输出」。
      postApi.outputs(projectId.value),
    ])
    outputs.value = outputRows.rows
    const stateByNo = new Map(stateRows.rows.map((row) => [Number(row.no ?? 0), row]))
    // 分集接口不回传时长，但时间线里有真实片段终点：能算出来的就写进这一行，
    // 列与统计卡同源，算不出来的继续留「—」。
    episodes.value = episodeRows.rows.map((row, index) => {
      const merged = { ...row, no: row.no ?? index + 1 }
      const state = stateByNo.get(Number(merged.no))
      const withState = state
        ? {
            ...merged,
            state: String(state.status ?? ''),
            progress: String(state.progress ?? ''),
            outputId: String(state.output ?? ''),
            // 七步明细要留着：状态写着「已完成」而进度不足时，详情里得点名缺哪几步。
            steps: (state.steps ?? []) as Row[],
            doneSteps: Number(state.doneSteps ?? 0),
            totalSteps: Number(state.totalSteps ?? 0),
          }
        : { ...merged, state: '—', progress: '', outputId: '', steps: [] as Row[], doneSteps: 0, totalSteps: 0 }
      const ms = timelineDurationMs(findEpisodeTimeline(withState, timelineRows.rows))
      return ms === null ? withState : { ...withState, duration: formatDurationText(ms) }
    })
    timelines.value = timelineRows.rows
  } catch (cause) {
    // 读取失败要说出来：空分集表会被读成「这个项目还没有建集」。
    loadError.value = describeError(cause)
    return
  }
  await loadCovers()
}

function open(row: Row) {
  panel.open(String(row.id ?? ''))
}

function timelineFor(row: Row) {
  return findEpisodeTimeline(row, timelines.value)
}

/** 时长合计只累加时间线里真实的片段终点：没有数据就给「—」，不按集数估一个数。 */
const durationSum = computed(() => durationTotals(episodes.value, (row) => timelineFor(row)))
const durationText = computed(() => (durationSum.value.covered ? formatDurationText(durationSum.value.totalMs) : '—'))
const durationHint = computed(() => {
  if (!episodes.value.length) return '建集后按时间线统计'
  if (!durationSum.value.covered) return `${episodes.value.length} 集都还没有可计时的时间线`
  return durationSum.value.missing
    ? `${durationSum.value.covered} 集有真实时长，${durationSum.value.missing} 集未出片`
    : `${durationSum.value.covered} 集全部有真实时长`
})

/** 空表分两种：一集没建，还是建了时间线却没建集——后者要如实说，不能让人以为还没开工。 */
const emptyCopy = computed(() => episodesEmptyCopy(episodes.value.length, timelines.value))

/** 封面清单：项目级封面与按集封面同在后端台账里，页面只按用途铺开。 */
const coverRows = computed(() => groupCoverRows(covers.value))
const coverStatusText = computed(() =>
  missingCoverText(covers.value, 'episode', Number(activeEpisode.value?.no ?? 0)),
)

async function loadCovers() {
  try {
    const page = await postApi.covers(projectId.value)
    covers.value = page.rows
  } catch {
    covers.value = []
  }
}

/** 按集生成封面：三档一次出齐，已存在的档位复用，提示里给出新出与复用张数。 */
async function makeCovers(row: Row) {
  const episode = Number(row.no ?? 0)
  if (!episode) return
  try {
    const result = await postApi.generateCovers(projectId.value, {
      scope: 'episode',
      episode,
    })
    ui.toast(coverResultText(result), 'ok')
    await loadCovers()
  } catch (error) {
    ui.toast(describeError(error), 'bad')
  }
}

/** 整剧封面：剧名与总集数出图，用于投放与详情页，不绑定单集。 */
async function makeProjectCovers() {
  try {
    const result = await postApi.generateCovers(projectId.value, { scope: 'project' })
    ui.toast(coverResultText(result), 'ok')
    await loadCovers()
  } catch (error) {
    ui.toast(describeError(error), 'bad')
  }
}

/** 口型闸门：该集最新一次结论为未通过时，出片与渲染都先在页面这一层拦下。 */
async function lipSyncBlockedText(row: Row): Promise<string> {
  const episode = Number(row.no ?? 0)
  if (!episode) return ''
  try {
    const checks = await audioApi.lipSyncChecks(projectId.value, episode)
    return lipSyncOutputBlockReason(checks.rows)
  } catch {
    // 取不到校验单时不替后端做决定：真有问题由输出接口返回明确原因。
    return ''
  }
}

async function output(row: Row) {
  const blocked = episodeOutputBlockReason(row, timelineFor(row), projectStore.current)
  if (blocked) {
    ui.toast(blocked, 'bad')
    return
  }
  const lipSync = await lipSyncBlockedText(row)
  if (lipSync) {
    ui.toast(lipSync, 'bad')
    return
  }
  const timeline = timelineFor(row)
  // 真实后端的时间线带记录编号，输出时必须把它和成片素材一起提交；演示数据只有业务版本号。
  if (timeline?.record_id) {
    await outputWithAsset(row, timeline)
    return
  }
  const yes = await ui.confirm(
    '输出第 ' + row.no + ' 集成片',
    `将按 ${timeline?.version || row.timeline || '当前时间线'} 生成第 ${row.no} 集成片，已有输出不会被覆盖；失败可回到时间线重新合成。`,
  )
  if (!yes) return
  await postApi.outputEpisode(projectId.value, String(row.no))
  ui.toast(`第 ${row.no} 集已输出`)
  await load()
}

/** 真实后端要求输出绑定成片素材：渲染产物必须先登记在素材库，不能只报一个集号。 */
async function outputWithAsset(row: Row, timeline: Row | null) {
  if (!timeline || !timeline.record_id) {
    ui.toast(`第 ${row.no} 集缺少时间线记录编号，无法提交输出`, 'bad')
    return
  }
  const ep = Number(row.no)
  const videos = (await assetApi.list(projectId.value, 100)).rows.filter(
    (item) => String(item.kind ?? '') === 'video',
  )
  // 素材可按集归属：本集成片优先，其次才是未绑定分集的通用成片。
  const assets = [
    ...videos.filter((item) => Number(item.ep ?? 0) === ep),
    ...videos.filter((item) => !Number(item.ep ?? 0)),
  ]
  if (!assets.length) {
    ui.toast(
      videos.length
        ? `本项目没有第 ${ep} 集或未归属分集的成片素材，请先在素材库上传该集成片`
        : '本项目还没有成片素材，请先在素材库登记渲染产物后再输出',
      'bad',
    )
    return
  }
  ui.openDialog({
    title: `输出第 ${row.no} 集成片`,
    subtitle: `绑定时间线 ${timeline.version} 与该集渲染产物；同一时间线只能输出一次，重新输出需先冻结新版本。`,
    fields: [
      {
        key: 'assetId',
        label: '成片素材',
        type: 'select',
        required: true,
        options: assets.map((item) => ({
          value: String(item.id),
          label: `${item.name} · ${Number(item.ep ?? 0) ? `第 ${item.ep} 集` : '未归属分集'} · ${item.size} · ${item.status}`,
        })),
      },
      { key: 'note', label: '输出说明', type: 'textarea', rows: 2, placeholder: '可选：说明合成基准或替换原因' },
    ],
    submitLabel: '输出',
    onSubmit: async (values) => {
      await postApi.outputEpisode(projectId.value, String(row.no), {
        timelineId: String(timeline.record_id),
        assetId: String(values.assetId ?? ''),
        note: String(values.note ?? ''),
      })
      ui.toast(`第 ${row.no} 集已输出`)
      await load()
    },
  })
}

/** 渲染成片：由后端按该集冻结时间线拼接视频轨并直接生成集输出。
 *
 * 页面端不再要求用户先去素材库找片：点一次就完成「出片 + 登记素材 + 建集输出」。
 */
async function render(row: Row) {
  const timeline = timelineFor(row)
  if (!timeline) {
    ui.toast(`第 ${row.no} 集还没有时间线，先到时间线页铺轨并冻结`, 'bad')
    return
  }
  if (String(timeline.status ?? '') !== '已冻结') {
    ui.toast(`第 ${row.no} 集时间线尚未冻结，先冻结后再渲染`, 'bad')
    return
  }
  const lipSync = await lipSyncBlockedText(row)
  if (lipSync) {
    ui.toast(lipSync, 'bad')
    return
  }
  const yes = await ui.confirm(
    `渲染第 ${row.no} 集成片`,
    `将按 ${timeline.version} 真实拼接视频轨、保留原声并内嵌字幕文本，渲染完成后自动登记成片并生成第 ${row.no} 集输出；同一冻结版本只能出片一次。`,
  )
  if (!yes) return
  const result = await postApi.renderEpisode(projectId.value, String(row.no), {
    timelineId: timeline.record_id ? String(timeline.record_id) : undefined,
  })
  const duration = Number(result?.render?.durationMs ?? 0)
  const variantsText = variantsSummary(result?.variants)
  ui.toast(
    `第 ${row.no} 集成片已渲染${duration ? `，时长 ${formatDuration(duration)}` : ''}${variantsText ? `；${variantsText}` : ''}`,
    'ok',
  )
  await load()
}

function formatDuration(milliseconds: number) {
  return formatDurationText(milliseconds)
}

async function qc(row: Row) {  const timeline = timelineFor(row)
  // 阶段不对时连确认框都不弹：填了、点了确定才被服务端退回来，等于白做一遍。
  const stageStopped = qualityStageBlockReason(projectStore.current)
  if (stageStopped) {
    ui.toast(stageStopped, 'bad')
    return
  }
  const blocked = timelineQcBlockReason(timeline)
  if (blocked) {
    ui.toast(`第 ${row.no} 集${blocked}`, 'bad')
    return
  }
  const yes = await ui.confirm(
    '提交第 ' + row.no + ' 集质检',
    `将按 ${timeline?.version} 执行单集质检，检查画质、音画同步与字幕时基；存在阻断项时会退回后期。`,
  )
  if (!yes) return
  await postApi.runQuality({ project: projectId.value, ep: row.no, version: timeline?.version, level: '单集级' })
  ui.toast(`第 ${row.no} 集质检已提交`)
  await load()
}

async function outputAll() {
  const blocked = batchOutputBlockReason(episodes.value, timelines.value, projectStore.current)
  if (blocked) {
    ui.toast(`批量输出被阻断：${blocked}`, 'bad')
    return
  }
  const pending = episodes.value.filter((row) => !row.outputId)
  if (!pending.length) {
    ui.toast('没有待输出的分集', 'ok')
    return
  }
  const yes = await ui.confirm(
    '批量输出',
    `将输出当前项目 ${pending.length} 个未输出分集，共 ${projectStore.current?.episodes ?? pending.length} 集项目口径；后端按集配对已冻结时间线与成片素材，成片生成后不可回退，失败可逐集重新输出。`,
    true,
  )
  if (!yes) return
  const result = await postApi.outputEpisodes(
    projectId.value,
    pending.map((row) => String(row.no)),
  )
  const created = Number(result.created ?? 0)
  const failed = Array.isArray(result.failed) ? result.failed : []
  if (failed.length) {
    const detail = failed
      .map((item) => `第 ${item.episode_number} 集（${String(item.message ?? '未说明原因')}）`)
      .join('；')
    ui.toast(`已输出 ${created} 集，${failed.length} 集未输出：${detail}`, 'bad')
  } else {
    ui.toast(`已输出 ${created} 集，未输出分集已清零`, 'ok')
  }
  await load()
}

function openTimeline(row: Row) {
  router.push({ path: '/post/timeline', query: { ep: String(row.no) } })
}

/** 改片名与简介：分集表里只存这两项可写信息，集号与状态不在这里改。 */
function rename(row: Row) {
  ui.openDialog({
    title: `改第 ${row.no} 集片名`,
    subtitle: `这一集现在叫「${row.title || '未命名'}」；改完立即生效，已出的成片与时间线按集号绑定，不受影响。`,
    fields: [
      {
        key: 'title',
        label: '分集标题',
        type: 'text',
        required: true,
        placeholder: '例如：雨夜重逢',
        value: String(row.title ?? ''),
      },
      {
        key: 'synopsis',
        label: '内容简介',
        type: 'textarea',
        rows: 3,
        placeholder: '可选：这一集讲什么',
        value: String(row.synopsis ?? ''),
      },
    ],
    submitLabel: '保存',
    onSubmit: async (values) => {
      await postApi.updateEpisode(String(row.id), {
        title: String(values.title ?? ''),
        synopsis: String(values.synopsis ?? ''),
      })
      ui.toast(`第 ${row.no} 集改名为「${String(values.title ?? '').trim()}」`)
      await load()
    },
  })
}

onMounted(load)
</script>
