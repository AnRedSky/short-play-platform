<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitle }}</p>
      </div>
      <div class="canvas-meta">
        <span class="pill">{{ shots.length }} 镜 · {{ totalSeconds }} 秒</span>
        <span class="pill accent">{{ pending }} 镜待生成</span>
      </div>
    </header>

    <!-- 镜头清单 -->
    <div v-if="step === 'shots'" class="shot-grid">
      <button
        v-for="shot in shots"
        :key="shot.id"
        type="button"
        class="shot-card"
        :class="{ 'is-selected': shot.id === selectedId }"
        @click="emit('select', String(shot.id))"
      >
        <span class="shot-frame" aria-hidden="true">
          <i>{{ shot.frame }}</i>
        </span>
        <span class="shot-head">
          <b>{{ shotLabel(shot) }}</b>
          <span class="pill" :class="statusTone(shotStatusText(shot.status))">{{ shotStatusText(shot.status) }}</span>
        </span>
        <span class="shot-meta">{{ shot.angle }} · {{ shot.move }}</span>
        <span class="shot-desc">{{ shot.desc }}</span>
        <span v-if="shot.vfx" class="shot-note">视觉：{{ shot.vfx }}</span>
        <span v-if="shot.ambience" class="shot-note">环境声：{{ shot.ambience }}</span>
        <span class="shot-foot">
          <span>{{ shotDurationText(shot.duration) }}</span>
          <span>{{ shot.chars || '空镜' }}</span>
        </span>
      </button>
    </div>

    <!-- 镜头属性 -->
    <div v-else-if="step === 'prop'" class="prop-board">
      <article v-if="selected" class="prop-main">
        <div class="prop-frame">
          <span class="prop-frame-tag">{{ selected.frame }} · {{ selected.angle }}</span>
          <b>{{ shotLabel(selected) }}</b>
        </div>
        <p class="prop-desc">{{ selected.desc }}</p>
        <dl>
          <div><dt>运镜</dt><dd>{{ selected.move }}</dd></div>
          <div><dt>镜头</dt><dd>{{ selected.lens }}</dd></div>
          <div><dt>时长</dt><dd>{{ selected.duration }}</dd></div>
          <div><dt>情绪</dt><dd>{{ selected.emotion }}</dd></div>
          <div><dt>角色</dt><dd>{{ selected.chars || '空镜' }}</dd></div>
          <div><dt>台词</dt><dd>{{ selected.line || '（无台词）' }}</dd></div>
        </dl>
        <p class="prop-hint">要改时长、描述或台词，切到右侧“属性”页签；改动会进入保存队列。</p>
      </article>
      <p v-else class="empty">先在上一步或右侧资源面板选中一个镜头。</p>
    </div>

    <!-- 生成参数 -->
    <div v-else class="param-table">
      <div class="param-head">
        <span>镜号</span><span>模型</span><span>时长</span><span>参考组合</span><span>质检</span><span>状态</span>
      </div>
      <article v-for="shot in shots" :key="shot.id" class="param-row" @click="emit('select', String(shot.id))">
        <span class="mono">{{ shotLabel(shot) }}</span>
        <span>{{ shot.model || '未指定' }}</span>
        <span>{{ shotDurationText(shot.duration) }}</span>
        <span class="param-refs">{{ shot.refs || '—' }}</span>
        <span class="pill" :class="statusTone(qualityText(shot.quality))">{{ qualityText(shot.quality) }}</span>
        <span class="pill" :class="statusTone(shotStatusText(shot.status))">{{ shotStatusText(shot.status) }}</span>
      </article>
      <p v-if="!shots.length" class="empty">本集还没有镜头参数。</p>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 分镜设计画布：镜头清单、镜头属性、生成参数三个步骤。 */
import { computed } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { secondsOf, statusTone } from '../helpers'
import { shotLabel } from '../../../../composables/shotLabel'
import { isShotPending, qualityText, shotDurationText, shotStatusText } from '../../../../composables/shotStatus'

const props = defineProps<{ shots: Row[]; ep: number; selectedId: string; step: string }>()
const emit = defineEmits<{ (event: 'select', id: string): void }>()

const totalSeconds = computed(() => props.shots.reduce((total, shot) => total + secondsOf(shot.duration), 0))
/** 待生成的镜头：草稿也算，不按中文正则硬匹配，否则英文状态一条都数不进。 */
const pending = computed(() => props.shots.filter((shot) => isShotPending(shot.status)).length)
const selected = computed(() => props.shots.find((shot) => String(shot.id) === props.selectedId))

const title = computed(() => ({
  shots: `分镜设计 · 镜头清单（第 ${props.ep} 集）`,
  prop: '分镜设计 · 镜头属性',
  param: '分镜设计 · 生成参数',
}[props.step] ?? '分镜设计'))

const subtitle = computed(() => ({
  shots: '镜头卡按拍摄顺序排列；景别、机位、运镜与时长直接决定生成任务参数。',
  prop: '逐项确认选中镜头的画面、镜头、情绪与台词，作为生成与配音的共同依据。',
  param: '每个镜头的模型、时长、参考组合与质检状态，是生成任务的实际入参。',
}[props.step] ?? ''))
</script>

<style scoped>
.canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.canvas-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.canvas-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.canvas-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.canvas-meta { display: flex; gap: var(--space-1); flex-wrap: wrap; }
.shot-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); gap: var(--space-2); overflow: auto; align-content: start; padding-right: 4px; }
.shot-card {
  display: flex; flex-direction: column; gap: 6px; padding: 10px; text-align: left; cursor: pointer;
  background: var(--ds-surface-1); border: 1px solid var(--ds-border);
  border-radius: var(--radius-m); box-shadow: var(--shadow-1); min-width: 0;
  transition: border-color var(--motion-fast) var(--ease-out), transform var(--motion-fast) var(--ease-out);
}
.shot-card:hover { border-color: var(--ds-border-strong); transform: translateY(-1px); }
.shot-card.is-selected { border-color: var(--ds-interactive); box-shadow: var(--shadow-2); }
.shot-frame {
  position: relative; display: flex; flex-direction: column; justify-content: space-between;
  aspect-ratio: 16 / 9; padding: 6px; border-radius: var(--radius-s);
  background: linear-gradient(145deg, #1a2029, #101319);
  border: 1px solid var(--ds-border); color: var(--ds-text-muted); overflow: hidden;
}
.shot-frame i { font-size: 11px; font-style: normal; color: var(--ds-text-muted); }
.shot-head { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.shot-head b { font-family: var(--mono); font-size: 12px; color: var(--ds-text-primary); }
.shot-meta { font-size: 11.5px; color: var(--ds-text-muted); }
.shot-desc { font-size: 12px; line-height: 1.55; color: var(--ds-text-secondary); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.shot-foot { display: flex; justify-content: space-between; gap: 6px; margin-top: auto; font-size: 11px; color: var(--ds-text-muted); }
.shot-note { font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.prop-board { flex: 1; min-height: 0; overflow: auto; }
.prop-main { display: grid; gap: 12px; padding: 14px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.prop-frame {
  display: flex; flex-direction: column; justify-content: space-between; gap: 8px;
  aspect-ratio: 16 / 9; max-height: 260px; padding: 12px; border-radius: var(--radius-s);
  background: linear-gradient(150deg, #1a2029, #0d1016); border: 1px solid var(--ds-border);
}
.prop-frame-tag { font-size: 11.5px; color: var(--ds-text-muted); }
.prop-frame b { font-family: var(--mono); font-size: 12px; color: var(--ds-interactive); }
.prop-desc { margin: 0; font-size: 13px; line-height: 1.7; color: var(--ds-text-primary); }
.prop-main dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px 12px; margin: 0; }
.prop-main dl div { display: grid; gap: 2px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.prop-main dt { font-size: 10.5px; color: var(--ds-text-muted); }
.prop-main dd { margin: 0; font-size: 12px; line-height: 1.55; color: var(--ds-text-secondary); overflow-wrap: anywhere; }
.prop-hint { margin: 0; font-size: 11px; color: var(--ds-text-muted); }
.param-table { display: flex; flex-direction: column; gap: 2px; overflow: auto; min-height: 0; }
.param-head, .param-row { display: grid; grid-template-columns: 72px 108px 52px minmax(0, 1.6fr) 64px 64px; gap: 8px; align-items: center; padding: 8px 10px; font-size: 11.5px; }
.param-head { color: var(--ds-text-muted); font-size: 10.5px; border-bottom: 1px solid var(--ds-border); }
.param-row { cursor: pointer; color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.param-row:hover { border-color: var(--ds-border-strong); }
.param-refs { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ds-text-muted); }
.mono { font-family: var(--mono); }
.param-row .pill { justify-self: start; }
.empty { margin: var(--space-2) 0; font-size: 12px; color: var(--ds-text-muted); }

@media (max-width: 900px) {
  .prop-main dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 720px) {
  .param-head { display: none; }
  .param-row { grid-template-columns: 64px minmax(0, 1fr) 64px; }
  .param-row > span:nth-child(2), .param-row > span:nth-child(3), .param-row > span:nth-child(5) { display: none; }
}
</style>
