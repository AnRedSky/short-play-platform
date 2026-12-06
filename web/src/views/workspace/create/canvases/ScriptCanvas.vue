<template>
  <section class="canvas script-canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitle }}</p>
      </div>
      <div class="canvas-meta">
        <span v-if="script" class="pill accent">{{ scriptVersionText(script.version) }} · {{ scriptStatusLabel(script) }}</span>
        <span class="pill" title="按拍摄单位统计：同一处场景的一组镜头记一个镜组，与正文的「场」不是同一口径">{{ scenes.length }} 个镜组 · {{ shots.length }} 镜</span>
      </div>
    </header>

    <!-- 分场目录：左侧场次、右侧逐镜正文 -->
    <div v-if="step === 'scenes' && !shots.length" class="sheet">
      <p class="sheet-empty">
        本集还没有正文场次。回到「正文」用「生成场次结构」按本集大纲排场，或「新增场次」开始写；
        排完分镜后，这里才会按场次汇总镜头与台词。
      </p>
    </div>

    <div v-else-if="step === 'scenes'" class="script-body">
      <nav class="scene-rail" aria-label="镜组目录">
        <button
          v-for="scene in scenes"
          :key="scene.no"
          type="button"
          class="scene-item"
          :class="{ 'is-active': scene.no === activeScene }"
          @click="activeScene = scene.no"
        >
          <span class="scene-no">第 {{ scene.no }} 镜组</span>
          <span class="scene-meta">{{ scene.shots.length }} 镜 · {{ scene.seconds }} 秒</span>
        </button>
      </nav>

      <div class="sheet">
        <div class="sheet-head">
          <span>第 {{ activeScene }} 镜组</span>
          <span class="sheet-hint">{{ activeShots.length }} 个镜头，点击镜头编辑台词与画面描述</span>
        </div>

        <article
          v-for="shot in activeShots"
          :key="shot.id"
          class="line-block"
          :class="{ 'is-selected': shot.id === selectedId }"
        >
          <button type="button" class="line-summary" @click="emit('select', String(shot.id))">
            <span class="line-no">{{ shot.no }}</span>
            <span class="line-slug">{{ shot.frame }} · {{ shot.angle }} · {{ shot.duration }}</span>
            <span class="line-chars">{{ shot.chars || '—' }}</span>
          </button>
          <p class="line-desc">{{ shot.desc }}</p>
          <p class="line-text">{{ shot.line || '（无台词）' }}</p>

          <div v-if="shot.id === selectedId" class="line-edit">
            <label>
              <span>画面描述</span>
              <textarea
                :value="shot.desc"
                rows="2"
                @input="emit('update', { id: String(shot.id), field: 'desc', value: ($event.target as HTMLTextAreaElement).value })"
              />
            </label>
            <label>
              <span>台词</span>
              <textarea
                :value="shot.line"
                rows="2"
                @input="emit('update', { id: String(shot.id), field: 'line', value: ($event.target as HTMLTextAreaElement).value })"
              />
            </label>
          </div>
        </article>

        <p v-if="!activeShots.length" class="sheet-empty">本场还没有镜头。分镜阶段排完镜头后，这里会按场次显示逐镜台词与画面描述。</p>
      </div>
    </div>

    <!-- 台词校对：只保留台词，便于逐句润色 -->
    <div v-else-if="step === 'lines'" class="line-sheet">
      <div class="sheet-head">
        <span>全 {{ scenes.length }} 个镜组 · {{ lineCount }} 句台词</span>
        <span class="sheet-hint">点开任意一句即可改写；空白台词以“（无台词）”标记</span>
      </div>

      <article
        v-for="shot in shots"
        :key="shot.id"
        class="line-block"
        :class="{ 'is-selected': shot.id === selectedId }"
      >
        <button type="button" class="line-summary" @click="emit('select', String(shot.id))">
          <span class="line-no">{{ shot.no }}</span>
          <span class="line-slug">第 {{ shotScene(shot) || '—' }} 场 · {{ shot.chars || '无角色' }}</span>
        </button>
        <p class="line-text">{{ shot.line || '（无台词）' }}</p>

        <div v-if="shot.id === selectedId" class="line-edit">
          <label>
            <span>台词</span>
            <textarea
              :value="shot.line"
              rows="2"
              @input="emit('update', { id: String(shot.id), field: 'line', value: ($event.target as HTMLTextAreaElement).value })"
            />
          </label>
        </div>
      </article>

      <p v-if="!shots.length" class="sheet-empty">本集还没有分镜镜头，暂时无法逐句校对台词；先在分镜阶段排出镜头。</p>
    </div>

    <!-- 版本与锁稿：剧本台账 -->
    <div v-else class="version-panel">
      <article class="version-card">
        <header>
          <b>{{ script?.version || '未建立版本' }}</b>
          <span class="pill" :class="statusTone(script?.status)">{{ script?.status || '草稿' }}</span>
        </header>
        <dl>
          <div><dt>集数</dt><dd>{{ script?.episodes ?? '—' }} 集</dd></div>
          <div><dt>场次</dt><dd>{{ script?.scenes ?? '—' }} 场</dd></div>
          <div><dt>镜头</dt><dd>{{ script?.shots ?? '—' }} 镜</dd></div>
          <div><dt>台词</dt><dd>{{ script?.lines ?? '—' }} 句</dd></div>
          <div><dt>锁定</dt><dd>{{ lockText }}</dd></div>
          <div><dt>本集</dt><dd>第 {{ ep }} 集 · {{ scenes.length }} 个镜组 · {{ shots.length }} 镜</dd></div>
        </dl>
        <p class="version-note">锁定后正文只读；需要改稿先在审核节点解冻，再由下游重新拆解镜头。</p>
      </article>

      <ol class="scene-ledger">
        <li v-for="scene in scenes" :key="scene.no">
          <b>第 {{ scene.no }} 场</b>
          <span>{{ scene.shots.length }} 镜</span>
          <span>{{ scene.seconds }} 秒</span>
          <span class="ledger-chars">{{ charsOf(scene.shots) }}</span>
        </li>
      </ol>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 剧本创作画布：分场目录、台词校对、版本与锁稿三个步骤共用一套数据。 */
import { computed, ref, watch } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { secondsOf, statusTone } from '../helpers'
import { scriptStatusLabel, scriptVersionText } from '../domain/script-status'
import { shotScene } from '../../../../composables/shotLabel'

const props = defineProps<{ shots: Row[]; script?: Row; ep: number; selectedId: string; step: string }>()
const emit = defineEmits<{
  (event: 'select', id: string): void
  (event: 'update', payload: { id: string; field: 'desc' | 'line'; value: string }): void
}>()

interface SceneGroup { no: string; shots: Row[]; seconds: number }

const scenes = computed<SceneGroup[]>(() => {
  const groups = new Map<string, Row[]>()
  for (const shot of props.shots) {
    const key = String(shot.scene ?? '01')
    groups.set(key, [...(groups.get(key) ?? []), shot])
  }
  return [...groups.entries()].map(([no, list]) => ({
    no,
    shots: list,
    seconds: list.reduce((total, shot) => total + secondsOf(shot.duration), 0),
  }))
})

const activeScene = ref(scenes.value[0]?.no ?? '01')
watch(() => props.ep, () => { activeScene.value = scenes.value[0]?.no ?? '01' })
watch(scenes, (list) => {
  if (!list.some((scene) => scene.no === activeScene.value)) activeScene.value = list[0]?.no ?? '01'
})

const activeShots = computed(() => scenes.value.find((scene) => scene.no === activeScene.value)?.shots ?? [])
const lineCount = computed(() => props.shots.filter((shot) => String(shot.line ?? '').trim()).length)
const lockText = computed(() => (String(props.script?.locked ?? '') === '已锁定' || props.script?.locked === true ? '已锁定' : '未锁定'))
const title = computed(() => ({
  scenes: '剧本创作 · 分场目录',
  lines: '剧本创作 · 台词校对',
  version: '剧本创作 · 版本与锁稿',
}[props.step] ?? '剧本创作'))
const subtitle = computed(() => ({
  scenes: '按分场顺序校对正文，改动进入保存队列；右侧 AI 编剧助手给建议，资源面板可看镜头级设定。',
  lines: '只显示台词与说话人，适合逐句润色；改动同样进入保存队列。',
  version: '查看剧本版本、体量与锁定状态，确定本集能改到什么程度。',
}[props.step] ?? ''))

function charsOf(list: Row[]) {
  const names = [...new Set(list.map((shot) => String(shot.chars ?? '')).filter(Boolean))]
  return names.length ? names.join('、') : '无角色'
}
</script>

<style scoped>
.canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.canvas-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.canvas-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.canvas-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.canvas-meta { display: flex; align-items: center; gap: var(--space-1); flex-wrap: wrap; }
.script-body { display: grid; grid-template-columns: 152px minmax(0, 1fr); gap: var(--space-2); min-height: 0; flex: 1; }
.scene-rail { display: flex; flex-direction: column; gap: 4px; overflow: auto; padding-right: 4px; }
.scene-item {
  display: flex; flex-direction: column; gap: 2px; min-width: 0; padding: 8px 10px; text-align: left; cursor: pointer;
  border: 1px solid var(--ds-border); border-radius: var(--radius-m);
  background: var(--ds-surface-1); color: var(--ds-text-muted);
}
.scene-item:hover { border-color: var(--ds-border-strong); color: var(--ds-text-secondary); }
.scene-item.is-active { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); color: var(--ds-text-primary); }
.scene-no { font-size: 13px; font-weight: 640; white-space: nowrap; }
.scene-meta { min-width: 0; font-size: 11px; color: var(--ds-text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sheet, .line-sheet { display: flex; flex-direction: column; gap: 8px; overflow: auto; padding-right: 4px; min-height: 0; }
.line-sheet { flex: 1; }
.sheet-head { display: flex; align-items: baseline; gap: 8px; font-size: 12.5px; color: var(--ds-text-secondary); }
.sheet-head > span:first-child { white-space: nowrap; }
.sheet-hint { color: var(--ds-text-muted); font-size: 11.5px; }
.line-block { border: 1px solid var(--ds-border); border-radius: var(--radius-m); background: var(--ds-surface-1); padding: 10px 12px; }
.line-block.is-selected { border-color: var(--ds-interactive-line); background: var(--ds-surface-2); }
.line-summary { display: flex; align-items: center; gap: 8px; width: 100%; padding: 0; border: 0; background: none; cursor: pointer; text-align: left; color: var(--ds-text-muted); }
.line-no { font-family: var(--mono); font-size: 12px; color: var(--ds-interactive); }
.line-slug { font-size: 11.5px; color: var(--ds-text-muted); }
.line-chars { margin-left: auto; font-size: 11.5px; color: var(--ds-text-secondary); }
.line-desc { margin: 8px 0 0; font-size: 13px; line-height: 1.7; color: var(--ds-text-primary); }
.line-text { margin: 6px 0 0; font-size: 13px; line-height: 1.7; color: var(--ds-text-secondary); font-style: italic; }
.line-edit { display: grid; gap: 8px; margin-top: 10px; }
.line-edit label { display: grid; gap: 4px; font-size: 11.5px; color: var(--ds-text-muted); }
.line-edit textarea { width: 100%; resize: vertical; padding: 8px 10px; font-size: 12.5px; line-height: 1.6; color: var(--ds-text-primary); background: var(--ds-surface-3); border: 1px solid var(--ds-border); border-radius: var(--radius-s); font-family: inherit; }
.line-edit textarea:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 1px; }
.sheet-empty { margin: var(--space-3) 0; font-size: 12.5px; color: var(--ds-text-muted); }
.version-panel { display: grid; grid-template-columns: minmax(0, 1fr) minmax(240px, .8fr); gap: var(--space-2); flex: 1; min-height: 0; overflow: auto; }
.version-card { display: grid; gap: 10px; align-content: start; padding: 14px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.version-card header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.version-card header b { font-size: 15px; color: var(--ds-text-primary); }
.version-card dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 12px; margin: 0; }
.version-card dl div { display: grid; gap: 2px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.version-card dt { font-size: 10.5px; color: var(--ds-text-muted); }
.version-card dd { margin: 0; font-size: 12.5px; color: var(--ds-text-secondary); }
.version-note { margin: 0; font-size: 11px; line-height: 1.6; color: var(--ds-text-muted); }
.scene-ledger { list-style: none; display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; }
.scene-ledger li { display: flex; align-items: center; gap: 10px; padding: 8px 10px; font-size: 11.5px; color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.scene-ledger b { min-width: 64px; color: var(--ds-text-primary); font-family: var(--mono); font-size: 11.5px; }
.ledger-chars { margin-left: auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ds-text-muted); }

@media (max-width: 1000px) {
  .version-panel { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 720px) {
  .script-body { grid-template-columns: minmax(0, 1fr); }
  .scene-rail { flex-direction: row; overflow-x: auto; overflow-y: hidden; padding-bottom: 4px; }
  .scene-item { flex: none; width: auto; max-width: 62vw; }
  .scene-meta { display: none; }
}
</style>
