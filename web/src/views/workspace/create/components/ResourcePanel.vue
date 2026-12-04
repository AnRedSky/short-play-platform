<template>
  <aside class="resource-panel" :class="{ 'is-open': visible }" aria-label="资源面板">
    <div class="rp-tabs" role="tablist">
      <button
        v-for="tab in resourceTabs"
        :key="tab.key"
        type="button"
        role="tab"
        class="rp-tab"
        :class="{ 'is-active': tab.key === activeTab }"
        :aria-selected="tab.key === activeTab"
        @click="emit('update:tab', tab.key)"
      >
        {{ tab.label }}
      </button>
      <button type="button" class="rp-close" aria-label="关闭资源面板" @click="emit('toggle')">×</button>
    </div>

    <div class="rp-body">
      <template v-if="activeTab === 'cast'">
        <div class="rp-head">
          <span>角色 {{ characters.length }}</span>
          <small>与本集分镜绑定的角色卡</small>
        </div>
        <button
          v-for="row in characters"
          :key="row.id"
          type="button"
          class="rp-row"
          :class="{ 'is-selected': selectedCastId === String(row.id) }"
          @click="emit('select', { kind: 'cast', id: String(row.id) })"
        >
          <span class="rp-row-main">
            <b>{{ row.name }}</b>
            <small>{{ row.look }}</small>
          </span>
          <span class="pill" :class="statusTone(row.status)">{{ row.version }}</span>
        </button>
      </template>

      <template v-else-if="activeTab === 'scene'">
        <div class="rp-head">
          <span>场景 {{ locations.length }}</span>
          <small>光影、色板与道具参考</small>
        </div>
        <button
          v-for="row in locations"
          :key="row.id"
          type="button"
          class="rp-row"
          @click="emit('select', { kind: 'scene', id: String(row.id) })"
        >
          <span class="rp-row-main">
            <b>{{ row.name }}</b>
            <small>{{ row.light }} · {{ row.color }}</small>
          </span>
          <span class="pill">{{ row.version }}</span>
        </button>
      </template>

      <template v-else-if="activeTab === 'asset'">
        <div class="rp-head">
          <span>素材 {{ assets.length }}</span>
          <small>项目内已登记素材</small>
        </div>
        <div v-for="row in assets.slice(0, 12)" :key="row.id" class="asset-row">
          <span class="asset-thumb" aria-hidden="true">{{ String(row.type ?? '素材').slice(0, 1) }}</span>
          <span class="rp-row-main">
            <b>{{ row.name }}</b>
            <small>{{ row.cat }} · {{ row.size }} · {{ row.status }}</small>
          </span>
          <button
            type="button"
            class="rp-add"
            disabled
            title="素材引用尚未接入：暂不改动镜头素材，需引用时请在上传台账里登记后重新选择"
          >
            引用
          </button>
        </div>
      </template>

      <template v-else-if="activeTab === 'ai'">
        <div class="rp-head">
          <span>AI 参数</span>
          <small>作用于本集生成任务</small>
        </div>
        <label class="rp-field">
          <span>视频能力</span>
          <select :value="ai.model" @change="patch('model', ($event.target as HTMLSelectElement).value)">
            <option v-for="model in models" :key="model" :value="model">{{ model }}</option>
            <option v-if="models.length === 0" :value="ai.model">按能力路由（多帧合成或外部视频网关）</option>
          </select>
          <small class="muted">列表来自本项目用过的模型；平台不自带视频推理，能力由多帧合成适配器或外部网关承担。</small>
        </label>
        <label class="rp-field">
          <span>画幅</span>
          <select :value="ai.ratio" @change="patch('ratio', ($event.target as HTMLSelectElement).value)">
            <option value="1080×1920 · 竖屏">1080×1920 · 竖屏</option>
            <option value="1920×1080 · 横屏">1920×1080 · 横屏</option>
            <option value="1080×1080 · 方屏">1080×1080 · 方屏</option>
          </select>
        </label>
        <label class="rp-field">
          <span>单镜时长上限 <em>{{ ai.maxDuration }} 秒</em></span>
          <input v-model.number="aiDraft.maxDuration" type="range" min="3" max="12" step="1" @change="patch('maxDuration', aiDraft.maxDuration)" />
        </label>
        <label class="rp-field">
          <span>一致性强度 <em>{{ ai.consistency }}%</em></span>
          <input v-model.number="aiDraft.consistency" type="range" min="0" max="100" step="5" @change="patch('consistency', aiDraft.consistency)" />
        </label>
        <p class="rp-note">一致性越高越贴近角色卡，但会牺牲动作幅度；超过 80% 需人工复核。</p>
      </template>

      <template v-else>
        <div class="rp-head">
          <span>属性</span>
          <small>{{ propTitle }}</small>
        </div>
        <template v-if="shot">
          <div class="rp-kv"><em>镜头</em><span>{{ shotLabel(shot) }} · {{ shot.frame || '镜头' }}</span></div>
          <div class="rp-kv"><em>机位</em><span>{{ shot.angle }} · {{ shot.move }}</span></div>
          <div class="rp-kv"><em>参考</em><span>{{ shot.refs }}</span></div>
          <div class="rp-kv"><em>模型</em><span>{{ shot.model }}</span></div>
          <label class="rp-field">
            <span>时长（秒）</span>
            <input :value="secondsOf(shot.duration)" type="number" min="1" max="20" @change="emit('update:shot', { id: String(shot.id), field: 'duration', value: `${($event.target as HTMLInputElement).value} 秒` })" />
          </label>
          <label class="rp-field">
            <span>画面描述</span>
            <textarea :value="shot.desc" rows="3" @input="emit('update:shot', { id: String(shot.id), field: 'desc', value: ($event.target as HTMLTextAreaElement).value })" />
          </label>
          <label class="rp-field">
            <span>台词</span>
            <textarea :value="shot.line" rows="2" @input="emit('update:shot', { id: String(shot.id), field: 'line', value: ($event.target as HTMLTextAreaElement).value })" />
          </label>
        </template>
        <template v-else-if="cast">
          <div class="rp-kv"><em>角色</em><span>{{ cast.name }} · {{ cast.id }}</span></div>
          <div class="rp-kv"><em>外观</em><span>{{ cast.look }}</span></div>
          <div class="rp-kv"><em>服装</em><span>{{ cast.costume }}</span></div>
          <div class="rp-kv"><em>禁用</em><span>{{ cast.forbid }}</span></div>
          <div class="rp-kv"><em>版本</em><span>{{ cast.version }} · {{ cast.reuse }}</span></div>
        </template>
        <template v-else-if="scene">
          <div class="rp-kv"><em>场景</em><span>{{ scene.name }}</span></div>
          <div class="rp-kv"><em>布局</em><span>{{ scene.layout }}</span></div>
          <div class="rp-kv"><em>光影</em><span>{{ scene.light }}</span></div>
          <div class="rp-kv"><em>色板</em><span>{{ scene.color }}</span></div>
          <div class="rp-kv"><em>道具</em><span>{{ scene.props }}</span></div>
        </template>
        <p v-else class="rp-empty">在分镜或角色画布中点选一个对象，这里显示它的可编辑属性。</p>
      </template>
    </div>
  </aside>
</template>

<script setup lang="ts">
/** 右侧资源面板：五页签承载角色、场景、素材、AI 参数与当前对象属性。 */
import { computed, reactive, watch } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { resourceTabs, secondsOf, statusTone, type AiParams, type ResourceTab } from '../helpers'
import { shotLabel } from '../../../../composables/shotLabel'

const props = defineProps<{
  activeTab: ResourceTab
  visible: boolean
  characters: Row[]
  locations: Row[]
  assets: Row[]
  models: string[]
  ai: AiParams
  shot?: Row
  cast?: Row
  scene?: Row
  selectedCastId: string
}>()

const emit = defineEmits<{
  (event: 'update:tab', tab: ResourceTab): void
  (event: 'toggle'): void
  (event: 'select', payload: { kind: 'cast' | 'scene' | 'shot'; id: string }): void
  (event: 'update:ai', payload: Partial<AiParams>): void
  (event: 'update:shot', payload: { id: string; field: 'desc' | 'line' | 'duration'; value: string }): void
}>()

const aiDraft = reactive({ maxDuration: props.ai.maxDuration, consistency: props.ai.consistency })
watch(
  () => props.ai,
  (value) => { aiDraft.maxDuration = value.maxDuration; aiDraft.consistency = value.consistency },
  { deep: true },
)

function patch<K extends keyof AiParams>(key: K, value: AiParams[K]) {
  emit('update:ai', { [key]: value } as Partial<AiParams>)
}

const propTitle = computed(() => {
  if (props.shot) return `镜头 ${shotLabel(props.shot)}`
  if (props.cast) return `角色 ${props.cast.name}`
  if (props.scene) return `场景 ${props.scene.name}`
  return '未选择对象'
})
</script>

<style scoped>
.resource-panel {
  display: flex; flex-direction: column; min-width: 0;
  background: var(--ds-surface-1); border-left: 1px solid var(--ds-border);
  overflow: hidden;
}
.rp-tabs {
  display: flex; align-items: center; gap: 2px; padding: 6px 8px; overflow-x: auto; scrollbar-width: none;
  border-bottom: 1px solid var(--ds-border); background: var(--ds-surface-2);
  position: sticky; top: 0; z-index: 1;
}
.rp-tab {
  flex: 0 0 auto; padding: 4px 6px; font-size: 11.5px; cursor: pointer; white-space: nowrap;
  color: var(--ds-text-muted); background: transparent;
  border: 1px solid transparent; border-radius: var(--radius-s);
}
.rp-tab:hover { color: var(--ds-text-secondary); background: var(--ds-surface-3); }
.rp-tab.is-active { color: var(--ds-text-primary); background: var(--ds-surface-3); border-color: var(--ds-interactive-line); }
.rp-close { display: none; padding: 0 6px; font-size: 15px; line-height: 1; cursor: pointer; color: var(--ds-text-muted); background: none; border: 0; }
.rp-body { display: flex; flex-direction: column; gap: 6px; padding: 8px; overflow: auto; min-height: 0; }
.rp-head { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; padding: 2px 2px 4px; font-size: 11.5px; color: var(--ds-text-secondary); }
.rp-head small { font-size: 10.5px; color: var(--ds-text-muted); }
.rp-row {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 7px 9px; text-align: left; cursor: pointer;
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s);
  color: var(--ds-text-muted);
}
.rp-row:hover { border-color: var(--ds-border-strong); }
.rp-row.is-selected { border-color: var(--ds-interactive); background: var(--ds-surface-3); }
.rp-row-main { display: grid; gap: 1px; min-width: 0; }
.rp-row-main b { font-size: 12px; font-weight: 620; color: var(--ds-text-primary); }
.rp-row-main small { font-size: 10.5px; color: var(--ds-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.asset-row { display: flex; align-items: center; gap: 8px; padding: 6px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.asset-thumb {
  display: grid; place-items: center; width: 34px; height: 28px; flex: none;
  border-radius: 4px; font-size: 11px; color: var(--ds-text-muted);
  background: linear-gradient(145deg, #1a2029, #101319); border: 1px solid var(--ds-border);
}
.rp-add {
  flex: none; padding: 2px 6px; font-size: 10.5px; cursor: pointer;
  color: var(--ds-interactive); background: transparent;
  border: 1px solid var(--ds-interactive-line); border-radius: var(--radius-s);
}
.rp-add:hover { background: var(--ds-interactive-soft); }
.rp-field { display: grid; gap: 4px; padding: 4px 2px; font-size: 11.5px; color: var(--ds-text-muted); }
.rp-field em { font-style: normal; float: right; color: var(--ds-text-secondary); }
.rp-field select, .rp-field input[type='number'] {
  height: 28px; padding: 0 6px; font-size: 12px; color: var(--ds-text-primary);
  background: var(--ds-surface-3); border: 1px solid var(--ds-border); border-radius: var(--radius-s);
}
.rp-field textarea {
  resize: vertical; padding: 6px 8px; font-size: 12px; line-height: 1.6; font-family: inherit;
  color: var(--ds-text-primary); background: var(--ds-surface-3);
  border: 1px solid var(--ds-border); border-radius: var(--radius-s);
}
.rp-field input[type='range'] { width: 100%; accent-color: var(--ds-interactive); }
.rp-kv { display: grid; grid-template-columns: 32px minmax(0, 1fr); gap: 6px; font-size: 11.5px; line-height: 1.55; }
.rp-kv em { font-style: normal; color: var(--ds-text-muted); }
.rp-kv span { color: var(--ds-text-secondary); }
.rp-note, .rp-empty { margin: 4px 2px; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-muted); }

@media (max-width: 1100px) {
  .resource-panel {
    position: absolute; top: 0; right: 0; bottom: 0; width: min(300px, 86vw); z-index: 20;
    transform: translateX(102%); transition: transform var(--motion-nav) var(--ease-out);
    box-shadow: var(--shadow-3);
  }
  .resource-panel.is-open { transform: translateX(0); }
  .rp-close { display: block; }
}

@media (prefers-reduced-motion: reduce) {
  .resource-panel { transition: none; }
}
</style>
