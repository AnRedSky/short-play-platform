<template>
  <section class="page">
    <PageHeader kicker="ASSETS / LIBRARY" title="素材库" desc="图片、视频、音频与其他素材统一在这里管理：每条素材都带版本、校验和与授权标记，可按分类、质检与放行筛选。">
      <HeadActions>
        <button class="btn" @click="load">刷新</button>
        <button class="btn primary" :disabled="!session.can('asset.manage')" :title="session.can('asset.manage') ? undefined : permissionHint('asset.manage')" @click="upload">登记资产</button>
      </HeadActions>
    </PageHeader>

    <StatCards :items="[
      { label: '资产', value: assets.length },
      { label: '正式', value: assets.filter(row => row.formal).length },
      { label: '待检', value: assets.filter(row => String(row.qc).includes('待检')).length },
      { label: '需处理', value: assets.filter(row => assetRightsBlockReason(row)).length },
    ]" />

    <div class="toolbar act-bar" style="margin: 14px 0">
      <input v-model="search" class="search" placeholder="搜索资产名 / 编号 / 类型" />
      <select v-model="query.cat" class="filter">
        <option value="">分类 · 全部</option>
        <option v-for="item in categories" :key="item" :value="item">{{ item }}</option>
      </select>
      <select v-model="query.qc" class="filter">
        <option value="">质检 · 全部</option>
        <option v-for="item in qcOptions" :key="item" :value="item">{{ qcText(item) }}</option>
      </select>
      <select v-model="query.gate" class="filter">
        <option value="">放行 · 全部</option>
        <option value="ready">可进入生产</option>
        <option value="blocked">需处理授权 / 质检</option>
      </select>
      <select v-model="query.ep" class="filter">
        <option value="">分集 · 全部</option>
        <option v-for="item in episodeOptions" :key="item" :value="item">{{ epText(Number(item)) }}</option>
      </select>
      <span class="filter-count">{{ visible.length }} / {{ assets.length }} 个资产</span>
    </div>

    <div class="card" style="margin: 0 0 14px">
      <div class="card-head">
        <h3 class="card-title">跨项目素材</h3>
        <span class="pill">{{ crossRows.length }} 条</span>
      </div>
      <p class="card-sub">在本人可见的全部项目内检索；收藏是个人常用标记，复用只建引用、不复制文件。</p>
      <div class="toolbar act-bar">
        <input
          v-model="crossQuery"
          class="search"
          placeholder="搜索标题或编号，回车检索"
          @keydown.enter="loadCross"
        />
        <select v-model="crossKind" class="filter" @change="loadCross">
          <option value="">种类 · 全部</option>
          <option value="image">图片资产</option>
          <option value="video">成片与交付资产</option>
          <option value="audio">音频资产</option>
          <option value="subtitle">字幕资产</option>
          <option value="document">文档资产</option>
        </select>
        <label class="tag" style="display: inline-flex; align-items: center; gap: 6px">
          <input v-model="crossFavorites" type="checkbox" @change="loadCross" /> 只看收藏
        </label>
        <button class="btn" @click="loadCross">检索</button>
        <span class="filter-count">{{ crossSummary }}</span>
      </div>
      <p v-if="crossLoading" class="muted">正在检索可见项目内的素材…</p>
      <div class="grid asset-grid">
        <div v-for="row in crossRows" :key="String(row.id)" class="card asset-card">
          <div class="card-head">
            <div>
              <h3 class="card-title">{{ row.name }}</h3>
              <p class="card-sub">{{ row.ownerName }} · {{ row.code }} · {{ row.cat }}</p>
            </div>
            <button
              class="btn"
              :aria-label="row.favorited ? `取消收藏 ${row.name}` : `收藏 ${row.name}`"
              @click="toggleFavorite(row)"
            >
              {{ row.favorited ? '★ 已收藏' : '☆ 收藏' }}
            </button>
          </div>
          <p class="card-sub">被复用 {{ row.reuseCount }} 次 · {{ row.size }}</p>
          <button
            class="btn primary"
            :disabled="!session.can('asset.manage') || reuseAction(row, projectStore.currentId).disabled"
            :title="session.can('asset.manage') ? reuseAction(row, projectStore.currentId).hint : permissionHint('asset.manage')"
            @click="reuseAsset(row)"
          >
            {{ reuseAction(row, projectStore.currentId).label }}
          </button>
        </div>
      </div>
      <EmptyState
        v-if="!crossLoading && !crossRows.length"
        title="没有匹配的跨项目素材"
        desc="换关键词或取消收藏筛选；也可以先在源项目上传素材。"
        icon="▦"
        compact
      />
    </div>

    <div v-if="reuseRows.length" class="card" style="margin: 0 0 14px">
      <div class="card-head">
        <h3 class="card-title">本项目复用清单</h3>
        <span class="pill">{{ reuseRows.length }} 条</span>
      </div>
      <p class="card-sub">这些素材来自其他项目：文件与质检仍在源项目，解除复用只删引用。</p>
      <div v-for="row in reuseRows" :key="String(row.referenceId)" class="list-row">
        <span class="k">{{ row.name }}<span class="muted"> · {{ row.ownerName }}</span></span>
        <span class="v">
          <button class="btn" @click="removeReuse(row)">解除复用</button>
        </span>
        <p v-if="row.note" class="muted" style="grid-column: 1 / -1">{{ row.note }}</p>
      </div>
    </div>

    <div class="grid asset-grid">
      <div
        v-for="asset in visible"
        :key="asset.id"
        class="card asset-card"
        role="button"
        tabindex="0"
        :aria-label="`查看资产 ${asset.name}`"
        style="cursor: pointer"
        @click="open(asset)"
        @keydown.enter.prevent="open(asset)"
      >
        <div class="card-head">
          <div>
            <h3 class="card-title">{{ asset.name }}</h3>
            <p class="card-sub">{{ asset.cat }} · {{ asset.type }} · {{ epText(asset.ep) }}</p>
          </div>
          <StatusPill :status="asset.status" />
        </div>
        <div class="asset-thumb">
          <span class="thumb-icon" aria-hidden="true">▧</span>
          <span class="thumb-label">暂无预览</span>
          <span class="thumb-id">{{ asset.code }} · {{ asset.version }}</span>
        </div>
        <div class="asset-meta" style="display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px">
          <span class="tag">{{ asset.size }}</span>
          <span class="tag">引用 {{ asset.refs }}</span>
          <span class="tag">{{ qcText(asset.qc) }}</span>
        </div>
        <div class="card-sub" style="margin-top: 6px">{{ rightsText(asset.rights) }}</div>
        <p v-if="assetRightsBlockReason(asset)" class="muted text-bad" style="margin: 6px 0 0">
          需处理：{{ assetRightsBlockReason(asset) }}
        </p>
      </div>
      <EmptyState
        v-if="!visible.length"
        :title="onlyNarrowed ? '没有符合当前条件的资产' : '素材库里还没有资产'"
        :desc="onlyNarrowed
          ? '清空搜索词与分类、质检、放行筛选项后再看。'
          : '在页面右上角上传第一份素材；视频阶段生成的产物、封面与成片也会自动归档到这里。'"
        icon="▦"
        style="grid-column: 1/-1"
      />
    </div>

    <AppDrawer
      :open="panel.isOpen.value"
      :title="activeAsset ? `${activeAsset.code} · ${activeAsset.name}` : '资产详情'"
      :subtitle="activeAsset ? `${activeAsset.cat} · ${activeAsset.version}` : '链接中的资产可能已被删除'"
      @close="panel.close"
    >
      <div v-if="activeAsset" style="display: grid; gap: 12px">
        <div class="act-bar">
          <button class="btn" @click="copy(activeAsset)">复制资产编号</button>
          <button class="btn" @click="$router.push('/quality/reports')">查看质检</button>
          <button class="btn" @click="panel.close">关闭</button>
        </div>

        <div v-if="activeBlock" class="notice warn">{{ activeBlock }}</div>
        <div v-else class="notice ok">授权与质检状态满足生产放行条件。</div>

        <dl class="kv-lite">
          <dt>资产</dt><dd>{{ activeAsset.code }}</dd>
          <dt>项目</dt><dd>{{ activeAsset.project || '未归属项目' }}</dd>
          <dt>分类 / 类型</dt><dd>{{ activeAsset.cat }} / {{ activeAsset.type }}</dd>
          <dt>归属分集</dt><dd>{{ epText(activeAsset.ep) }}</dd>
          <dt>版本</dt><dd>{{ activeAsset.version }}（共 {{ activeAsset.versions }} 版）</dd>
          <dt>来源</dt><dd>{{ activeAsset.origin }}</dd>
          <dt>创建 / 执行</dt><dd>{{ activeAsset.creator }} / {{ activeAsset.executor }}</dd>
          <dt>规格</dt><dd>{{ activeAsset.size }}</dd>
          <dt>校验和</dt><dd>{{ activeAsset.checksum }}</dd>
          <dt>质检</dt><dd>{{ qcText(activeAsset.qc) }}</dd>
          <dt>授权</dt><dd>{{ rightsText(activeAsset.rights) }}</dd>
          <dt>授权到期</dt><dd>{{ activeAsset.rightsExpiry || '未登记到期日' }}</dd>
          <dt>引用</dt><dd>{{ activeAsset.refs }} 处</dd>
          <dt>正式</dt><dd>{{ activeAsset.formal ? '是' : '否' }}</dd>
          <dt>说明</dt><dd>{{ activeAsset.note || '—' }}</dd>
        </dl>

        <div class="card" style="box-shadow: none; border: 1px solid var(--line)">
          <div class="card-head">
            <h3 class="card-title">引用关系</h3>
            <span class="pill">{{ activeAsset.refs }} 处</span>
          </div>
          <p class="card-sub" style="margin-bottom: 8px">按项目、分集、镜头与交付包回溯；引用变化需重新质检或补授权。</p>
          <p v-if="refsLoading" class="muted">正在加载引用关系…</p>
          <div v-for="ref in references" :key="`${ref.project}-${ref.object}-${ref.kind}`" class="list-row asset-ref-row">
            <span class="k">{{ ref.projectName }} · {{ ref.object }}</span>
            <span class="v"><StatusPill :status="ref.status" /></span>
            <p class="muted" style="grid-column: 1 / -1; margin: 4px 0 0">{{ ref.kind }} · {{ ref.detail }}</p>
          </div>
          <EmptyState v-if="!refsLoading && !references.length" title="暂无引用关系" desc="该资产尚未被项目、分集、镜头或交付包引用。" compact />
        </div>
      </div>
      <p v-else class="muted">资产不存在：链接中的资产可能已被删除。</p>
    </AppDrawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { assetApi } from '../../services/assets'
import { crossScopeSummary, reuseAction, toReuseRows } from '../../composables/assetSearch'
import { assetRightsBlockReason } from '../../composables/assetGate'
import { policyHint } from '../../composables/uploadGuard'
import { permissionHint } from '../../config/permissions'
import { useRoutePanel } from '../../composables/useRoutePanel'
import { useTableQuery } from '../../composables/useTableQuery'
import { useSessionStore } from '../../stores/session'
import { useProjectStore } from '../../stores/project'
import { useUiStore } from '../../stores/ui'
import type { Row } from '../../services/types.ts'
import PageHeader from '../../components/ui/PageHeader.vue'
import HeadActions from '../../components/ui/HeadActions.vue'
import StatCards from '../../components/ui/StatCards.vue'
import AppDrawer from '../../components/ui/AppDrawer.vue'
import EmptyState from '../../components/ui/EmptyState.vue'
import StatusPill from '../../components/ui/StatusPill.vue'

const session = useSessionStore()
const projectStore = useProjectStore()
const ui = useUiStore()

const assets = ref<Row[]>([])
const references = ref<Row[]>([])
const refsLoading = ref(false)
// 跨项目检索：结果来自可见项目合集，收藏只是个人标记，复用只建引用。
const crossQuery = ref('')
const crossKind = ref('')
const crossFavorites = ref(false)
const crossRows = ref<Row[]>([])
const crossSummary = ref('')
const crossLoading = ref(false)
const reuseRows = ref<Row[]>([])
const panel = useRoutePanel('asset')
const { search, filters: query, visible } = useTableQuery(assets, {
  search: (row) => `${row.name}${row.code}${row.id}${row.type}${epText(row.ep)}`,
  filter: (row, filters) => {
    if (filters.cat && row.cat !== filters.cat) return false
    if (filters.qc && row.qc !== filters.qc) return false
    if (filters.ep && Number(row.ep ?? 0) !== Number(filters.ep)) return false
    if (filters.gate === 'ready' && assetRightsBlockReason(row)) return false
    if (filters.gate === 'blocked' && !assetRightsBlockReason(row)) return false
    return true
  },
})
query.cat = ''
query.qc = ''
query.gate = ''
query.ep = ''

/** 空表要分清「库是空的」与「筛选没命中」：前者该教人上传，后者该让人清条件。 */
const onlyNarrowed = computed(
  () => Boolean(search.value) || Boolean(query.cat) || Boolean(query.qc) || Boolean(query.gate) || Boolean(query.ep),
)

const categories = computed(() => {
  const list = [...new Set(assets.value.map((row) => String(row.cat ?? '')).filter(Boolean))]
  return list.length ? list : ['人物资产', '场景资产', '道具资产', '音频资产', '成片与交付资产']
})
const qcOptions = computed(() => [...new Set(assets.value.map((row) => String(row.qc ?? '')).filter(Boolean))])
/** 分集筛选只列真实出现过的集号，避免给出空结果的下拉项。 */
const episodeOptions = computed(() =>
  [...new Set(assets.value.map((row) => Number(row.ep ?? 0)))].sort((a, b) => a - b).map(String),
)
function epText(value: unknown) {
  const ep = Number(value ?? 0)
  return ep > 0 ? `第 ${ep} 集` : '未归属分集'
}
const QC_TEXT: Record<string, string> = {
  PASS: '通过',
  'FAIL（合规）': '未通过（合规）',
}
function qcText(value: unknown) {
  return QC_TEXT[String(value ?? '')] ?? String(value ?? '—')
}
function rightsText(value: unknown) {
  return String(value ?? '—').replaceAll('AI 生成', '模型生成')
}
const activeAsset = computed(() => assets.value.find((row) => String(row.id) === panel.activeId.value) ?? null)
const activeBlock = computed(() => (activeAsset.value ? assetRightsBlockReason(activeAsset.value) : ''))

async function loadRefs(id: string) {
  if (!id) {
    references.value = []
    return
  }
  refsLoading.value = true
  try {
    references.value = await assetApi.references(id)
  } catch {
    references.value = []
  } finally {
    refsLoading.value = false
  }
}

async function load() {
  const assetRows = await assetApi.list(projectStore.currentId)
  assets.value = assetRows.rows
  await Promise.all([loadRefs(panel.activeId.value), loadReuse()])
}

/** 跨项目检索只读可见范围：失败时清空结果，不保留上一次的旧列表。 */
async function loadCross() {
  crossLoading.value = true
  try {
    const result = await assetApi.search({
      q: crossQuery.value.trim(),
      kind: crossKind.value || undefined,
      favorites: crossFavorites.value,
    })
    crossRows.value = result.rows
    crossSummary.value = crossScopeSummary(result)
  } catch {
    crossRows.value = []
    crossSummary.value = '跨项目检索失败，请稍后重试'
  } finally {
    crossLoading.value = false
  }
}

async function loadReuse() {
  try {
    reuseRows.value = toReuseRows(await assetApi.reuseList(projectStore.currentId))
  } catch {
    reuseRows.value = []
  }
}

async function toggleFavorite(row: Row) {
  const next = !row.favorited
  try {
    await assetApi.setFavorite(String(row.id ?? ''), next)
    row.favorited = next
    ui.toast(next ? '已加入收藏' : '已取消收藏')
  } catch {
    ui.toast('收藏失败，请确认素材仍在可见范围内', 'bad')
  }
}

async function reuseAsset(row: Row) {
  if (reuseAction(row, projectStore.currentId).disabled) return
  try {
    await assetApi.reuse(projectStore.currentId, String(row.id ?? ''))
    ui.toast('已复用为引用，未复制文件')
    await Promise.all([loadCross(), loadReuse()])
  } catch {
    ui.toast('复用失败，请确认素材仍在可见范围内', 'bad')
  }
}

async function removeReuse(row: Row) {
  try {
    await assetApi.unreuse(projectStore.currentId, String(row.referenceId ?? ''))
    ui.toast('已解除复用引用，源素材未受影响')
    await loadReuse()
  } catch {
    ui.toast('解除复用失败', 'bad')
  }
}

function open(row: Row) {
  panel.open(String(row.id ?? ''))
}

function copy(row: Row) {
  navigator.clipboard?.writeText(String(row.code ?? row.id)).then(() => ui.toast('已复制资产编号'), () => ui.toast('复制失败', 'bad'))
}

/** 真实模式的入库是文件上传：后端按文件类型判定素材种类，并记录归属分集。 */
async function uploadReal() {
  const policy = await assetApi.uploadPolicy()
  ui.openDialog({
    title: '登记资产',
    subtitle: '上传文件后由后端识别素材种类并写入项目素材库；填写集号可让该素材参与对应集的成片输出匹配。',
    wide: true,
    fields: [
      { key: 'file', label: '素材文件', type: 'file', required: true, hint: policyHint(policy) },
      { key: 'title', label: '资产名', required: true, placeholder: '例如：第 2 集成片 v3' },
      { key: 'episode', label: '归属分集', type: 'number', hint: '留空表示未绑定分集；成片输出只会优先匹配本集素材。' },
    ],
    submitLabel: '上传并登记',
    onSubmit: async (values) => {
      const file = values.file instanceof File ? values.file : null
      if (!file) throw new Error('请选择要上传的素材文件')
      const episode = Number(values.episode ?? 0)
      if (values.episode && (!Number.isInteger(episode) || episode < 1)) {
        throw new Error('归属分集必须是大于 0 的整数')
      }
      await assetApi.upload(projectStore.currentId, file, {
        title: String(values.title ?? '').trim() || file.name,
        episodeNumber: episode > 0 ? episode : undefined,
      })
      ui.toast('资产已上传并登记，进入待检队列')
      await load()
    },
  })
}

function upload() {
  void uploadReal()
}

watch(() => panel.activeId.value, (id) => {
  void loadRefs(id)
})
/** 真实模式下素材库按项目查询，切换项目必须重新拉取。 */
watch(() => projectStore.currentId, () => {
  void load()
  void loadCross()
})
onMounted(() => {
  void load()
  void loadCross()
})
</script>

<style scoped>
.asset-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(238px, 1fr));
  gap: 14px;
}

.asset-card {
  padding: 14px;
}

.asset-ref-row.list-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 4px 8px;
}

.asset-ref-row.list-row .k {
  min-width: 0;
  white-space: normal;
  overflow-wrap: anywhere;
}

.asset-ref-row.list-row .v {
  justify-self: end;
}

.asset-ref-row.list-row p {
  grid-column: 1 / -1;
}

/* 缩略图按 16:9 铺满卡片宽度；此前固定 64px 高度叠加 16/9 比例，
   实际宽度被压到约 110px，占位文案被挤成竖排。 */
.asset-thumb {
  width: 100%;
  height: auto;
  aspect-ratio: 16 / 9;
  display: grid;
  place-items: center;
  align-content: center;
  gap: 6px;
  padding: 0;
  border: 1px dashed var(--ds-border);
  border-radius: 8px;
  background:
    radial-gradient(120% 80% at 50% 0%, rgba(240, 163, 94, 0.06), transparent 70%),
    var(--ds-surface-2);
  color: var(--ds-text-muted);
  overflow: hidden;
}

.thumb-icon {
  position: static;
  left: auto;
  bottom: auto;
  padding: 0;
  background: none;
  font-size: 22px;
  line-height: 1;
  color: var(--ds-text-muted);
  opacity: 0.7;
}

.thumb-label {
  position: static;
  left: auto;
  bottom: auto;
  padding: 0;
  background: none;
  color: var(--ds-text-muted);
  font-size: 11px;
  white-space: nowrap;
}

.thumb-id {
  position: absolute;
  left: 8px;
  bottom: 6px;
  right: 8px;
  padding: 0;
  margin: 0;
  background: none;
  font-family: var(--mono);
  font-size: 9.5px;
  color: var(--ds-text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
