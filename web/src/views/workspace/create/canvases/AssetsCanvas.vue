<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitle }}</p>
      </div>
      <span class="pill">{{ metaText }}</span>
    </header>

    <!-- 角色档案 -->
    <p v-if="step === 'cast' && baselineText" class="baseline-summary">{{ baselineText }}</p>
    <div v-if="step === 'cast'" class="cast-grid">
      <article
        v-for="row in castRows"
        :key="row.id"
        class="cast-card"
        :class="{ 'is-selected': String(row.id) === selectedId }"
      >
        <header>
          <div>
            <h3>{{ row.name }}</h3>
            <p class="cast-sub">{{ row.id }} · {{ row.age }} 岁 · {{ row.build }}</p>
          </div>
          <span class="pill" :class="statusTone(row.status)">{{ row.status }}</span>
        </header>
        <dl>
          <dt>外观</dt><dd>{{ row.look }}</dd>
          <dt>服装</dt><dd>{{ row.costume }}</dd>
          <dt>禁用</dt><dd class="warn-text">{{ row.forbid }}</dd>
        </dl>
        <p class="cast-gap" :class="{ 'is-ok': !castGaps(row).length }">
          <template v-if="castGaps(row).length">
            档案缺 {{ castGaps(row).length }} 项：{{ castGaps(row).slice(0, 4).map((item) => item.label).join('、') }}{{ castGaps(row).length > 4 ? ' 等' : '' }}
          </template>
          <template v-else>档案七项已齐</template>
          <button v-if="castGaps(row).length" type="button" class="open-btn ghost" :aria-label="`去补档案：${row.name}`" @click="emit('cast-fix', String(row.id))">去补档案</button>
        </p>
        <p class="baseline-line" :class="`tone-${row.baseline?.tone ?? 'idle'}`">
          {{ row.baseline?.versionText ?? '未定基线' }} · {{ row.baseline?.coverageText ?? '未挂到任何集' }}
          <span v-if="row.baseline?.alert">｜{{ row.baseline?.alert }}</span>
        </p>
        <p v-if="row.baselineAction" class="baseline-action">下一步：{{ row.baselineAction }}</p>
        <footer>
          <span class="tag">{{ row.version }}</span>
          <span class="tag">{{ row.refs }} 张参考</span>
          <button type="button" class="open-btn ghost" @click="emit('baseline', row.baseline ?? { characterId: String(row.id), name: row.name })">定基线</button>
          <button type="button" class="open-btn ghost" :disabled="!row.baseline?.hasBaseline" @click="emit('baseline-apply', row.baseline ?? { characterId: String(row.id) })">挂到全剧</button>
          <button type="button" class="open-btn" @click="emit('select', String(row.id))">设为当前角色</button>
        </footer>
      </article>
      <p v-if="!castRows.length" class="empty">
        尚未建立角色档案：先到「故事创作 · 人物体系」新增人物，角色卡与外观基线在这里维护。
      </p>
    </div>

    <!-- 场景与道具 -->
    <div v-else-if="step === 'scene'" class="scene-board">
      <section class="board-col">
        <h3 class="board-title">
          场景 <small>{{ locations.length }} 处</small>
          <button type="button" class="open-btn board-add" @click="emit('scene-create')">新增场景档案</button>
        </h3>
        <article v-for="row in locations" :key="row.id" class="mini-card">
          <header>
            <b>{{ row.name }}</b>
            <span class="tag">{{ row.type }}</span>
          </header>
          <p class="mini-line">布局：{{ row.layout }}</p>
          <p class="mini-line">光线：{{ row.light }}</p>
          <p class="mini-line">色彩：{{ row.color }}</p>
          <p class="mini-line">陈设：{{ row.props }}</p>
          <p class="mini-gap" :class="{ 'is-ok': !sceneGaps(row).length }">
            <template v-if="sceneGaps(row).length">档案缺 {{ sceneGaps(row).length }} 项：{{ sceneGaps(row).join('、') }}</template>
            <template v-else>档案四项已齐</template>
          </p>
          <footer>
            <span class="tag">{{ row.version }}</span>
            <span class="tag">{{ row.refs }} 张参考</span>
            <span class="pill" :class="statusTone(row.status)">{{ row.status }}</span>
            <button type="button" class="open-btn ghost" :aria-label="`编辑场景档案：${row.name}`" @click="emit('scene-edit', row)">编辑档案</button>
          </footer>
        </article>
        <p v-if="!locations.length" class="empty">
          还没有场景档案。按正文里的地点名建档（例如 金光观 · 偏殿），定稿页的场景描述与状态变化就从这里取。
        </p>
      </section>

      <section class="board-col">
        <h3 class="board-title">
          道具 <small>{{ propsList.length }} 件</small>
          <button type="button" class="open-btn board-add" @click="emit('prop-create')">新增道具 / 服装</button>
        </h3>
        <article v-for="row in propsList" :key="row.id" class="mini-card">
          <header>
            <b>{{ row.name }}</b>
            <span class="tag">{{ row.type }}</span>
          </header>
          <p class="mini-line">外观：{{ row.look }}</p>
          <p class="mini-line">状态变化：{{ row.state || '未记录' }}</p>
          <p class="mini-line">归属：{{ row.owner }}</p>
          <p class="mini-gap" :class="{ 'is-ok': !propGaps(row).length }">
            <template v-if="propGaps(row).length">档案缺 {{ propGaps(row).length }} 项：{{ propGaps(row).join('、') }}</template>
            <template v-else>档案三项已齐</template>
          </p>
          <footer>
            <span class="tag">{{ row.version }}</span>
            <span class="tag">{{ row.version_status }}</span>
            <span class="tag">{{ row.refs }} 张参考</span>
            <button type="button" class="open-btn ghost" :aria-label="`编辑道具档案：${row.name}`" @click="emit('prop-edit', row)">编辑档案</button>
          </footer>
        </article>
        <p v-if="!propsList.length" class="empty">
          还没有道具台账。新增一件道具或服装后，定稿页的「道具」「服装」需求就从这里提取。
        </p>
      </section>
    </div>

    <!-- 参考素材 -->
    <div v-else class="asset-list">
      <div class="asset-head">
        <span>素材名称</span><span>类别</span><span>规格</span><span>版本</span><span>质检</span><span>状态</span>
      </div>
      <article v-for="row in assets" :key="row.id" class="asset-row">
        <span class="asset-name">{{ row.name }}<small>{{ row.origin }}</small></span>
        <span>{{ row.cat }}</span>
        <span>{{ row.size }}</span>
        <span class="mono">{{ row.version }}</span>
        <span class="pill" :class="statusTone(row.qc)">{{ row.qc }}</span>
        <span class="pill" :class="statusTone(row.status)">{{ row.status }}</span>
      </article>
      <p v-if="!assets.length" class="empty">本集还没有引用素材。</p>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 素材设定画布：角色档案、场景与道具、参考素材三个步骤。 */
import { computed } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { baselineActionHint } from '../../../../composables/visualBaseline'
import { statusTone } from '../helpers'
import { missingCastFields } from '../domain/cast-fields'
import { propArchiveGaps, sceneArchiveGaps } from '../domain/asset-fields'

const props = defineProps<{
  step: string
  characters: Row[]
  content?: Record<string, Record<string, string>>
  locations: Row[]
  propsList: Row[]
  assets: Row[]
  selectedId: string
  baselines?: {
    characterId: string
    name: string
    versionText: string
    coverageText: string
    alert: string
    tone: 'ok' | 'warn' | 'bad' | 'idle'
    hasBaseline: boolean
  }[]
  baselineText?: string
}>()
const emit = defineEmits<{
  (event: 'select', id: string): void
  (event: 'cast-fix', id: string): void
  (event: 'baseline', row: Record<string, unknown>): void
  (event: 'baseline-apply', row: Record<string, unknown>): void
  (event: 'prop-create'): void
  (event: 'scene-create'): void
  (event: 'prop-edit', row: Row): void
  (event: 'scene-edit', row: Row): void
}>()

/** 角色 id 到基线行的映射：卡片用角色 id 取自己的基线，不必再按顺序对齐。 */
const baselineOf = computed(() => {
  const map = new Map<string, NonNullable<typeof props.baselines>[number]>()
  for (const row of props.baselines ?? []) map.set(row.characterId, row)
  return map
})

/** 角色卡合并基线：模板里只读一份合并结果，避免逐处查表与空判。 */
const castRows = computed<Row[]>(() =>
  props.characters.map((row) => {
    const baseline = baselineOf.value.get(String(row.id)) ?? null
    // 还没有基线记录的角色也要给出下一步：「定基线再挂集」和「挂到全剧」是两种动作。
    const hintRow = baseline ?? {
      characterId: String(row.id),
      name: String(row.name ?? ''),
      versionText: '未定基线',
      coverageText: '未挂到任何集',
      alert: '',
      tone: 'idle' as const,
      hasBaseline: false,
    }
    return { ...row, baseline, baselineAction: baselineActionHint(hintRow) }
  }),
)

const confirmed = computed(() => props.characters.filter((row) => /已确认/.test(String(row.status))).length)

/** 档案缺口与人物体系用同一份字段表，避免这边说齐、定稿页说缺。 */
function castGaps(row: Row) {
  return missingCastFields(row, props.content?.[`cast.${row.id}`] ?? {})
}

/** 场景档案四项：定稿页取布局作场景描述、取光线作状态变化，都得在卡上可见。 */
function sceneGaps(row: Row) {
  return sceneArchiveGaps(row)
}

/** 道具三项：外观取最新版本、说明与归属决定交接时怎么用。 */
function propGaps(row: Row) {
  return propArchiveGaps(row)
}

const title = computed(() => ({
  cast: '素材设定 · 角色档案',
  scene: '素材设定 · 场景与道具',
  ref: '素材设定 · 参考素材',
}[props.step] ?? '素材设定'))

const subtitle = computed(() => ({
  cast: '角色卡是分镜与视频生成的唯一基准；改动外观需回滚已生成镜头。',
  scene: '场景确定空间、光线与陈设，道具单独记状态与归属，避免跨集穿帮。',
  ref: '参考素材登记规格、版本、质检与授权，只有正式素材能进入生成。',
}[props.step] ?? ''))

const metaText = computed(() => ({
  cast: `${props.characters.length} 位角色 · ${confirmed.value} 位已确认`,
  scene: `${props.locations.length} 处场景 · ${props.propsList.length} 件道具`,
  ref: `${props.assets.length} 份素材`,
}[props.step] ?? ''))
</script>

<style scoped>
.canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.canvas-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.canvas-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.canvas-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.cast-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(232px, 1fr)); gap: var(--space-2); overflow: auto; align-content: start; padding-right: 4px; }
.cast-card { display: flex; flex-direction: column; gap: 8px; padding: 12px; min-width: 0; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.cast-card.is-selected { border-color: var(--ds-interactive-line); background: var(--ds-surface-2); }
.cast-card header { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.cast-card h3 { margin: 0; font-size: 14px; font-weight: 650; color: var(--ds-text-primary); }
.cast-sub { margin: 2px 0 0; font-size: 11.5px; color: var(--ds-text-muted); }
.cast-gap { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-warning); }
.cast-gap.is-ok { color: var(--ds-success); }
.cast-gap .open-btn { min-height: 24px; padding: 0 8px; font-size: 10.5px; }
.cast-card dl { display: grid; grid-template-columns: 32px minmax(0, 1fr); gap: 4px 8px; margin: 0; font-size: 12px; }
.cast-card dt { color: var(--ds-text-muted); }
.cast-card dd { margin: 0; color: var(--ds-text-secondary); line-height: 1.55; }
.warn-text { color: var(--ds-warn); }
.cast-card footer { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: auto; }
.open-btn { margin-left: auto; padding: 4px 8px; font-size: 11.5px; cursor: pointer; color: var(--ds-interactive); background: transparent; border: 1px solid var(--ds-interactive-line); border-radius: var(--radius-s); }
.open-btn:hover { background: var(--ds-interactive-soft); }
.open-btn.ghost { margin-left: 0; color: var(--ds-text-secondary); border-color: var(--ds-border); }
.open-btn:disabled { cursor: not-allowed; opacity: 0.45; }
.baseline-summary { margin: 0; padding: 6px 10px; font-size: 11.5px; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.baseline-line { margin: 0; padding: 4px 8px; font-size: 11.5px; line-height: 1.5; color: var(--ds-text-muted); background: var(--ds-surface-2); border-radius: var(--radius-s); }
.baseline-line.tone-ok { color: var(--ds-success); }
.baseline-line.tone-warn { color: var(--ds-warn); }
.baseline-line.tone-bad { color: var(--ds-danger); }
.baseline-action { margin: 0; padding: 0 8px 2px; font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.scene-board { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); overflow: auto; align-content: start; padding-right: 4px; }
.board-col { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.board-title { display: flex; align-items: baseline; gap: 6px; margin: 0; font-size: 13px; font-weight: 640; color: var(--ds-text-secondary); }
.board-title small { font-size: 10.5px; color: var(--ds-text-muted); }
.board-add { margin-left: auto; font-size: 11px; }
.board-add:hover { background: var(--ds-interactive-soft); }
.board-add:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 2px; }
.mini-card { display: grid; gap: 4px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.mini-card header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.mini-card header b { font-size: 12.5px; color: var(--ds-text-primary); }
.mini-line { margin: 0; font-size: 11.5px; line-height: 1.55; color: var(--ds-text-muted); }
.mini-gap { margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-warning); }
.mini-gap.is-ok { color: var(--ds-success); }
.mini-card footer { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 2px; }
.asset-list { display: flex; flex-direction: column; gap: 2px; overflow: auto; min-height: 0; }
.asset-head, .asset-row { display: grid; grid-template-columns: minmax(0, 2.2fr) 72px 108px 48px 72px 52px; gap: 8px; align-items: center; padding: 8px 10px; font-size: 11.5px; }
.asset-head { color: var(--ds-text-muted); border-bottom: 1px solid var(--ds-border); font-size: 10.5px; }
.asset-row { color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.asset-name { display: grid; gap: 1px; min-width: 0; color: var(--ds-text-primary); }
.asset-name small { font-size: 10px; color: var(--ds-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.asset-row .pill { justify-self: start; }
.mono { font-family: var(--mono); }
.empty { margin: var(--space-2) 0; font-size: 12px; color: var(--ds-text-muted); }

@media (max-width: 720px) {
  .scene-board { grid-template-columns: minmax(0, 1fr); }
  .asset-head { display: none; }
  .asset-row { grid-template-columns: minmax(0, 1fr) 64px 72px; }
  .asset-row > span:nth-child(3), .asset-row > span:nth-child(4), .asset-row > span:nth-child(6) { display: none; }
}
</style>
