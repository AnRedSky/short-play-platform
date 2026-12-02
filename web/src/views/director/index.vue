<template>
  <section class="page">
    <PageHeader kicker="DIRECTOR / SHOTS" title="镜头契约" desc="镜头是下游生产的最小契约单元：画面、人物引用、台词、时长与质检项必须齐全才能派发。">
      <HeadActions>
        <button class="btn" @click="$router.push('/director/plan')">镜头计划</button>
        <button class="btn" @click="$router.push('/video/production')">视频生产队列</button>
        <button class="btn primary" :disabled="Boolean(actionBusy) || !session.can('production.write')" :title="session.can('production.write') ? undefined : permissionHint('production.write')" @click="batchSubmit">批量提交生成</button>
      </HeadActions>
    </PageHeader>

    <div class="toolbar act-bar" style="margin-bottom: 14px">
      <select v-model="query.ep" class="filter">
        <option value="">全部集</option>
        <option v-for="item in episodes" :key="item" :value="item">第 {{ item }} 集</option>
      </select>
      <input v-model="search" class="search" placeholder="搜索镜号 / 画面 / 台词" />
      <span class="filter-count">{{ visible.length }} / {{ shots.length }} 个镜头</span>
      <span class="grow"></span>
      <span class="card-sub">宽表默认展示前 60 条；筛选后自动收窄</span>
    </div>

    <div class="shot-grid-lite">
      <div
        v-for="shot in displayed"
        :key="shot.id"
        class="shot-card-lite"
        tabindex="0"
        role="button"
        :aria-label="`查看镜头 ${shot.no} 详情`"
        @click="open(shot)"
        @keydown.enter.prevent="open(shot)"
        @keydown.space.prevent="open(shot)"
        style="cursor: pointer"
      >
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span class="no">E{{ shot.ep }} · {{ shot.no }}</span>
          <StatusPill :status="shot.status" />
        </div>
        <div class="desc">{{ shot.desc }}</div>
        <div v-if="shot.line" class="card-sub" style="font-size: 11px">{{ shot.line }}</div>
        <div class="meta">
          <span class="tag">{{ shot.frame }}</span>
          <span class="tag">{{ shot.duration }}</span>
          <span class="tag">{{ shot.chars }}</span>
        </div>
      </div>
      <EmptyState
        v-if="!displayed.length"
        :title="onlyNarrowed ? '没有符合当前条件的镜头' : '这个项目还没有镜头'"
        :desc="onlyNarrowed
          ? '清空搜索词或切回「全部集数」再看。'
          : '镜头来自剧本拆解：在项目工作台「剧本」阶段完成拆解并固化计划后，这里会出现逐镜合同与产物。'"
        icon="▤"
        style="grid-column: 1/-1"
      />
    </div>

    <AppDrawer
      :open="panel.isOpen.value"
      :title="activeShot ? `E${activeShot.ep} · ${activeShot.no}` : '镜头详情'"
      :subtitle="activeShot?.id || '未找到该镜头'"
      @close="panel.close"
    >
      <div v-if="activeShot" style="display: grid; gap: 12px">
        <div class="act-bar">
          <button class="btn primary" :disabled="Boolean(actionBusy) || !session.can('production.write')" :title="session.can('production.write') ? undefined : permissionHint('production.write')" @click="submitOne(activeShot)">提交生成</button>
          <button class="btn" @click="loadCandidates(activeShot)">候选产物{{ candidates.length ? `（${candidates.length}）` : '' }}</button>
          <button class="btn" @click="copyId(activeShot)">复制镜头 ID</button>
        </div>
        <div v-if="candidates.length" style="display: grid; gap: 8px">
          <div v-for="row in candidates" :key="row.task_id" class="notice" :class="row.selected ? 'ok' : row.selectable ? 'info' : 'warn'">
            <div style="display: flex; gap: 10px; align-items: center; justify-content: space-between">
              <span>
                {{ row.id }} · {{ row.provider || '未标记' }} · {{ row.size_bytes }} 字节 · {{ row.mime_type }}
                <em v-if="row.selected" class="muted">（已选中）</em>
                <em v-else-if="!row.selectable" class="muted">（{{ row.materialized ? '任务未成功' : '产物未落盘' }}）</em>
              </span>
              <button
                v-if="row.selectable && !row.selected"
                class="btn"
                :disabled="!session.can('creation.write')"
                @click="selectCandidate(row)"
              >
                选用此版本
              </button>
            </div>
          </div>
        </div>
        <p v-else-if="candidatesLoaded" class="muted">该镜头还没有可入库的产物，先派发一条生成任务。</p>
        <dl class="kv-lite">
          <dt>画面</dt><dd>{{ activeShot.desc }}</dd>
          <dt>景别 / 机位 / 运镜</dt><dd>{{ activeShot.frame }} / {{ activeShot.angle }} / {{ activeShot.move }}</dd>
          <dt>镜头语言</dt><dd>{{ activeShot.lens }}</dd>
          <dt>人物</dt><dd>{{ activeShot.chars }}</dd>
          <dt>情绪</dt><dd>{{ activeShot.emotion }}</dd>
          <dt>台词</dt><dd>{{ activeShot.line || '—' }}</dd>
          <dt>声音</dt><dd>{{ activeShot.voice }}</dd>
          <dt>时长</dt><dd>{{ activeShot.duration }}</dd>
          <dt>引用资产</dt><dd>{{ activeShot.refs }}</dd>
          <dt>模型</dt><dd>{{ activeShot.model }}</dd>
          <dt>质检项</dt><dd>{{ activeShot.quality }}</dd>
          <dt>版本</dt><dd>{{ activeShot.version }}</dd>
        </dl>
      </div>
      <p v-else class="muted">记录不存在：链接中的镜头可能已删除，或不属于当前项目。</p>
    </AppDrawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { directorApi } from '../../services/director'
import { useTableQuery } from '../../composables/useTableQuery'
import { useRoutePanel } from '../../composables/useRoutePanel'
import { useActionGuard } from '../../composables/useActionGuard'
import { permissionHint } from '../../config/permissions'
import { describeError } from '../../api/errors'
import { findShotContractIssues, formatShotContractIssue } from '../../composables/breakdownGate'
import { useSessionStore } from '../../stores/session'
import { useProjectStore } from '../../stores/project'
import { useUiStore } from '../../stores/ui'
import type { Row } from '../../services/types.ts'
import PageHeader from '../../components/ui/PageHeader.vue'
import HeadActions from '../../components/ui/HeadActions.vue'
import AppDrawer from '../../components/ui/AppDrawer.vue'
import EmptyState from '../../components/ui/EmptyState.vue'
import StatusPill from '../../components/ui/StatusPill.vue'

const session = useSessionStore()
const projectStore = useProjectStore()
const ui = useUiStore()
/** 提交类动作统一护栏：防重复提交、失败必回显、成功才回读。 */
const actions = useActionGuard()
const actionBusy = actions.busy

const shots = ref<Row[]>([])
const panel = useRoutePanel('shot')
const { search, filters: query, visible } = useTableQuery(shots, {
  search: (row) => `${row.no}${row.desc}${row.line}${row.id}`,
  filter: (row, filters) => !filters.ep || String(row.ep) === filters.ep,
})

const episodes = computed(() => [...new Set(shots.value.map((row) => Number(row.ep)))].sort((a, b) => a - b))
const displayed = computed(() => visible.value.slice(0, 60))
/** 收窄过条件才提示「调筛选」；一颗镜头都没拆出来时，该说的是先做剧本拆解。 */
const onlyNarrowed = computed(() => Boolean(search.value) || Boolean(query.ep))
const activeShot = computed(() => {
  if (!panel.activeId.value) return null
  return shots.value.find((row) => String(row.id) === panel.activeId.value) ?? null
})

async function load() {
  const result = await directorApi.shots(projectStore.currentId, 999)
  shots.value = result.rows
}

function open(row: Row) {
  candidates.value = []
  candidatesLoaded.value = false
  panel.open(String(row.id ?? ''))
}

const candidates = ref<Row[]>([])
const candidatesLoaded = ref(false)

/** 镜头候选：业务编号对不上时先取记录标识，缺标识直接提示，不发无效请求。 */
function shotRef(row: Row): string {
  return String(row.record_id ?? row.recordId ?? '')
}

async function loadCandidates(row: Row) {
  const ref = shotRef(row)
  if (!ref) {
    ui.toast('该镜头缺少记录标识，无法读取候选产物', 'bad')
    return
  }
  const result = await directorApi.candidates(ref)
  candidates.value = result.rows
  candidatesLoaded.value = true
  if (!result.rows.length) ui.toast('该镜头还没有生成产物', 'info')
}

async function selectCandidate(row: Row) {
  const shot = activeShot.value
  if (!shot) return
  const result = await directorApi.selectCandidate(shotRef(shot), String(row.task_id ?? ''))
  const timeline = result?.timeline as Row | undefined
  if (timeline?.applied) {
    ui.toast(
      `已选用 ${row.id}，并回填到时间线 ${String(timeline.timeline ?? '')}${timeline.created ? '（新建版本）' : ''}`,
      'ok',
    )
  } else {
    ui.toast(`已选用 ${row.id}；${String(timeline?.reason ?? '下游剪辑只认这一条')}`, 'info')
  }
  await loadCandidates(shot)
}

async function submitOne(row: Row) {
  const issues = findShotContractIssues([row])
  if (issues.length) {
    ui.toast(formatShotContractIssue(issues[0]), 'bad')
    open(row)
    return
  }
  await actions.run(
    `提交镜头 ${row.no}`,
    () =>
      directorApi.createTask({
        project: projectStore.currentId,
        ep: row.ep,
        scene: row.scene,
        shot: row.no,
        kind: '视频生成',
        model: row.model,
        input: row.refs,
        output: 'MP4 1080×1920',
        est: parseInt(String(row.duration), 10) * 6 || 30,
      }),
    {
      success: `镜头 ${row.no} 已提交生成`,
      after: () => {
        panel.close()
        return load()
      },
    },
  )
}

async function batchSubmit() {
  const issues = findShotContractIssues(visible.value)
  if (issues.length) {
    ui.toast(`批量提交被阻断：${formatShotContractIssue(issues[0])}；共 ${issues.length} 条`, 'bad')
    const first = shots.value.find((row) => String(row.id) === issues[0].rowId)
    if (first) open(first)
    return
  }
  const targets = visible.value.slice(0, 10)
  await actions.confirmThen(
    '批量提交生成',
    `将为当前筛选出的 ${visible.value.length} 个镜头创建生成任务（每个镜头独立任务，可单独重试）。`,
    async () => {
      let created = 0
      for (const row of targets) {
        try {
          await directorApi.createTask({ project: projectStore.currentId, ep: row.ep, scene: row.scene, shot: row.no, kind: '视频生成', model: row.model, input: row.refs })
          created += 1
        } catch (error) {
          // 批量是逐条提交的：中途失败必须说清已经建了几条、断在第几条，避免重复补提。
          throw new Error(`已提交 ${created} 个、共 ${targets.length} 个；第 ${created + 1} 个（镜头 ${row.no}）失败：${describeError(error)}`)
        }
      }
      return created
    },
    { success: `已提交 ${Math.min(10, visible.value.length)} 个镜头任务（单次最多 10 条）`, after: load },
  )
}

function copyId(row: Row) {
  navigator.clipboard?.writeText(String(row.id)).then(() => ui.toast('已复制镜头 ID'), () => ui.toast('复制失败', 'bad'))
}

watch(() => projectStore.currentId, () => {
  if (panel.isOpen.value) panel.close()
  load()
})
onMounted(load)
</script>
