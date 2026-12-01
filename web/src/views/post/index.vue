<template>
  <section class="page">
    <PageHeader kicker="POST / TIMELINE" title="时间线与剪辑" desc="时间线是分集成片的唯一合成口径：轨道、片段与时基必须可复现。">
      <HeadActions>
        <button class="btn" @click="$router.push('/post/episodes')">分集成片</button>
        <button class="btn" v-if="session.can('post.write')" @click="createTimeline()">新建时间线</button>
        <button class="btn primary" v-if="session.can('post.write')" @click="submitQc()">提交质量检测</button>
      </HeadActions>
    </PageHeader>

    <div class="toolbar act-bar" style="margin-bottom: 14px">
      <select v-model.number="ep" class="filter filter-wide" @change="loadTimeline">
        <option v-for="item in episodes" :key="item.no" :value="Number(item.no)">第 {{ item.no }} 集 · {{ item.title }}</option>
      </select>
      <span class="filter-count">{{ timeline?.status }} · {{ timeline?.duration }} · 轨 {{ timeline?.tracks }}</span>
    </div>

    <div class="card" style="margin-bottom: 14px">
      <div class="card-head">
        <div>
          <h3 class="card-title">轨道视图</h3>
          <p class="card-sub">片段宽度按镜头时长比例渲染；白色片段表示待重生成。</p>
        </div>
        <span class="pill" :class="timeline?.stale ? 'warn' : 'ok'">{{ timeline?.stale ? '存在过期片段' : '全部最新' }}</span>
      </div>
      <div class="timeline-lanes">
        <div v-for="track in tracks" :key="track.name" class="lane">
          <span class="name">{{ track.name }}</span>
          <div class="track">
            <div v-for="clip in track.items || []" :key="clip.label" class="clip" :style="{ flex: `${clip.w || 20} 1 0`, borderColor: clip.label ? 'var(--line-strong)' : 'var(--line)' }">
              {{ clip.label }}
            </div>
          </div>
        </div>
      </div>
      <div class="act-bar" style="margin-top: 12px">
        <button class="btn" @click="rebuild()">重建片段索引</button>
        <button class="btn" @click="staleCheck">检查过期片段</button>
      </div>
    </div>

    <div class="spec-grid" style="grid-template-columns: minmax(0, 1.5fr) minmax(300px, 1fr)">
      <div class="card">
        <div class="card-head"><h3 class="card-title">分集时间线</h3></div>
        <DataTable :columns="columns" :rows="timelines" row-key="id" clickable @row-click="open" />
      </div>
      <aside class="spec-side">
        <div class="card">
          <div class="card-head"><h3 class="card-title">合成口径</h3></div>
          <dl class="kv-lite">
            <dt>时基</dt><dd>{{ timebaseText }}</dd>
            <dt>时长</dt><dd>{{ timeline?.duration }}</dd>
            <dt>片段</dt><dd>{{ timeline?.clips }} 个</dd>
            <dt>状态</dt><dd>{{ timeline?.status }}</dd>
          </dl>
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">输出前置</h3></div>
          <div class="checklist">
            <div class="ck"><i class="on">✓</i><span>视频轨无缺口</span></div>
            <div class="ck"><i class="on">✓</i><span>音频轨已混音</span></div>
            <div class="ck"><i class="on">✓</i><span>字幕轨时基对齐</span></div>
            <div class="ck"><i :class="{ on: !timeline?.stale }">{{ timeline?.stale ? '' : '✓' }}</i><span>无过期片段</span></div>
          </div>
        </div>
      </aside>
    </div>

    <AppDrawer
      :open="panel.isOpen.value"
      :title="activeTimeline ? `第 ${activeTimeline.ep} 集 · ${activeTimeline.version}` : '时间线详情'"
      :subtitle="activeTimeline?.status || '未找到该时间线'"
      @close="panel.close"
    >
      <div v-if="activeTimeline" style="display: grid; gap: 12px">
        <div class="act-bar">
          <button v-if="activeTimeline.status !== '已冻结'" class="btn primary" @click="freeze(activeTimeline)">冻结版本</button>
          <button class="btn primary" @click="submitQc(activeTimeline)">提交质检</button>
          <button class="btn" @click="rebuild(activeTimeline)">重建片段索引</button>
        </div>
        <dl class="kv-lite">
          <dt>项目 / 集</dt><dd>{{ activeTimeline.project }} · 第 {{ activeTimeline.ep }} 集</dd>
          <dt>时间线版本</dt><dd>{{ activeTimeline.version }}</dd>
          <dt>轨道 / 片段</dt><dd>{{ activeTimeline.tracks }} 轨 / {{ activeTimeline.clips }} 个片段</dd>
          <dt>时长</dt><dd>{{ activeTimeline.duration }}</dd>
          <dt>时基</dt><dd>{{ String(activeTimeline.timebase ?? '—').replace('PTS', '时间戳') }}</dd>
          <dt>状态</dt><dd>{{ activeTimeline.status }}</dd>
          <dt>过期片段</dt><dd>{{ activeTimeline.stale ? `${activeTimeline.stale} 个` : '无' }}</dd>
        </dl>
        <div class="notice" :class="activeTimeline.stale ? 'warn' : 'ok'">
          {{ activeTimeline.stale ? `有 ${activeTimeline.stale} 个过期片段，质检与分集输出会被阻断；重建索引只刷新片段引用，不覆盖已输出成片。` : '当前没有过期片段，质检与分集输出未被阻断；重建索引只刷新片段引用，不覆盖已输出成片。' }}
        </div>
      </div>
      <p v-else class="muted">记录不存在：链接中的时间线可能已删除，或不属于当前项目。</p>
    </AppDrawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { postApi } from '../../services/post'
import { projectApi } from '../../services/projects'
import { useRoutePanel } from '../../composables/useRoutePanel'
import { timelineQcBlockReason } from '../../composables/postGate'
import { useSessionStore } from '../../stores/session'
import { useProjectStore } from '../../stores/project'
import { useUiStore } from '../../stores/ui'
import type { Row } from '../../services/types.ts'
import PageHeader from '../../components/ui/PageHeader.vue'
import HeadActions from '../../components/ui/HeadActions.vue'
import DataTable, { type Column } from '../../components/ui/DataTable.vue'
import AppDrawer from '../../components/ui/AppDrawer.vue'

const session = useSessionStore()
const projectStore = useProjectStore()
const ui = useUiStore()
const route = useRoute()

const timelines = ref<Row[]>([])
const tracks = ref<Row[]>([])
const episodes = ref<Row[]>([])
const ep = ref<number | ''>('')
const timeline = ref<Row | null>(null)
const panel = useRoutePanel('post-timeline')
const activeTimeline = computed(() => timelines.value.find((row) => String(row.id) === panel.activeId.value) ?? null)
const timebaseText = computed(() => String(timeline.value?.timebase ?? '—').replace('PTS', '时间戳'))

const columns: Column[] = [
  { key: 'ep', label: '集', width: '48px', nowrap: true },
  { key: 'version', label: '版本', mono: true, nowrap: true },
  { key: 'tracks', label: '轨道', width: '52px', nowrap: true },
  { key: 'clips', label: '片段', width: '52px', nowrap: true },
  { key: 'duration', label: '时长', width: '64px', nowrap: true },
  { key: 'status', label: '状态', pill: true, width: '64px' },
  { key: 'stale', label: '过期片段', width: '82px', nowrap: true },
]

function routeEpisode() {
  const value = route.query.ep
  return typeof value === 'string' ? Number(value) : 0
}

async function load() {
  const [timelineRows, trackRows, episodeRows] = await Promise.all([
    postApi.timelines(projectStore.currentId),
    postApi.tracks(),
    postApi.episodes(projectStore.currentId),
  ])
  timelines.value = timelineRows.rows
  tracks.value = trackRows.rows
  episodes.value = episodeRows.rows
  const wanted = routeEpisode()
  const target = timelines.value.find((row) => Number(row.ep) === wanted) ?? timelines.value[0] ?? null
  timeline.value = target
  ep.value = Number(target?.ep ?? '')
}

async function loadTimeline() {
  timeline.value = timelines.value.find((row) => Number(row.ep) === Number(ep.value)) ?? timeline.value
}

function open(row: Row) {
  panel.open(String(row.id ?? ''))
}

/** 新建时间线：轨道按该集镜头自动铺好，避免用户从空白轨开始拼。
 *
 * 轨道类型与片段字段跟后端轨道字典对齐：类型用 `video/dialogue/subtitle`，
 * 片段给 `id/label/start/end`（毫秒），这样重建时片段时间与素材引用都能对上。
 */
async function tracksForEpisode(episode: number): Promise<Row[]> {
  const summary = await projectApi.summary(projectStore.currentId)
  const shots = (Array.isArray(summary.shots) ? summary.shots : []).filter(
    (row) => Number((row as Row).ep ?? 0) === episode,
  ) as Row[]
  let cursor = 0
  const videoItems = shots.map((shot, index) => {
    const seconds = Number(shot.duration ?? 3) || 3
    const label = String(shot.id ?? `SH-${index + 1}`)
    const item = { id: label, label, start: cursor, end: cursor + seconds * 1000 }
    cursor = item.end
    return item
  })
  if (!videoItems.length) {
    videoItems.push({ id: 'PLACEHOLDER', label: '待合成片段', start: 0, end: 8000 })
    cursor = 8000
  }
  const tail = Math.max(cursor, 4000)
  return [
    { kind: 'video', name: '视频轨', items: videoItems },
    { kind: 'dialogue', name: '对白轨', items: [{ id: 'A1', label: '对白混音', start: 0, end: tail }] },
    { kind: 'subtitle', name: '字幕轨', items: [{ id: 'S1', label: '简体中文字幕', start: 0, end: tail }] },
  ]
}

function createTimeline() {
  if (!episodes.value.length) {
    ui.toast('当前项目还没有分集，先建立分集再建时间线', 'bad')
    return
  }
  const firstEp = Number(timeline.value?.ep ?? episodes.value[0]?.no ?? 1)
  ui.openDialog({
    title: '新建时间线',
    subtitle: '按集铺好视频、音频、字幕三条轨；草稿可被同集新版本替代，冻结后不可覆盖。',
    submitLabel: '创建草稿',
    fields: [
      {
        key: 'episode',
        label: '集',
        type: 'select',
        value: String(firstEp),
        options: episodes.value.map((row) => ({ value: String(row.no), label: `第 ${row.no} 集 · ${row.title}` })),
      },
      { key: 'timebase', label: '时基（帧/秒）', type: 'number', value: 25, hint: '与剪辑工程一致，常用 25 或 30。' },
      { key: 'seconds', label: '时长（秒）', type: 'number', value: 60 },
      { key: 'note', label: '备注', type: 'textarea', value: '', rows: 3 },
    ],
    async onSubmit(values) {
      const episode = Number(values.episode)
      const tracks = await tracksForEpisode(episode)
      await postApi.createTimeline(projectStore.currentId, {
        episode,
        timebase: Number(values.timebase) || 25,
        durationMs: Math.round((Number(values.seconds) || 60) * 1000),
        tracks,
        note: String(values.note ?? ''),
      })
      ui.toast(`第 ${episode} 集时间线草稿已创建，冻结后才能出片`)
      await load()
    },
  })
}

async function freeze(row: Row) {
  const yes = await ui.confirm(
    '冻结时间线版本',
    `将冻结第 ${row.ep} 集 ${row.version}；冻结后该版本不可编辑，出片只认冻结版本。`,
  )
  if (!yes) return
  // 列表把业务编号放在 id、内部标识放在 record_id；冻结端点要的是内部标识。
  await postApi.freezeTimeline(String(row.record_id ?? row.id ?? ''))
  ui.toast(`第 ${row.ep} 集 ${row.version} 已冻结，可以出片`)
  await load()
}

async function submitQc(row: Row | null = timeline.value) {
  const blocked = timelineQcBlockReason(row)
  if (blocked) {
    ui.toast(blocked, 'bad')
    return
  }
  const target = row as Row
  const yes = await ui.confirm(
    '提交质量检测',
    `将按 ${target.version}（第 ${target.ep} 集）执行单集质检，覆盖画质、音画同步与字幕时基；存在阻断项时会退回后期。`,
  )
  if (!yes) return
  await postApi.runQuality({
    project: projectStore.currentId,
    ep: target.ep,
    version: target.version,
    level: '单集级',
  })
  ui.toast(`第 ${target.ep} 集质检任务已提交，报告可在质量报告页查看`)
}

async function rebuild(row: Row | null = timeline.value) {
  if (!row) {
    ui.toast('未选择时间线，不能重建片段索引', 'bad')
    return
  }
  if (!Number(row.stale ?? 0)) {
    ui.toast('当前没有过期片段，无需重建', 'ok')
    return
  }
  const yes = await ui.confirm(
    '重建片段索引',
    `将重新扫描第 ${row.ep} 集 ${row.version} 的 ${row.clips} 个片段并清除 ${row.stale} 个过期引用；已输出成片不会被覆盖。`,
  )
  if (!yes) return
  await postApi.rebuildTimeline(String(row.version), projectStore.currentId)
  ui.toast(`第 ${row.ep} 集片段索引已重建，过期片段已清零`)
  await load()
}

function staleCheck() {
  ui.toast(timeline.value?.stale ? '存在过期片段，请重建片段索引' : '无过期片段', timeline.value?.stale ? 'bad' : 'ok')
}

watch(() => route.query.ep, () => { if (routeEpisode()) loadTimeline() })
watch(() => projectStore.currentId, () => {
  if (panel.isOpen.value) panel.close()
  load()
})
onMounted(load)
</script>
