<template>
  <header class="ss-topbar">
    <div class="ss-work">
      <input
        class="ss-work-title"
        :value="title"
        aria-label="作品名称，可直接修改"
        maxlength="30"
        @input="title = ($event.target as HTMLInputElement).value"
        @blur="commitTitle"
        @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
      />
      <span class="ss-work-code">{{ store.doc.work.id }}</span>
    </div>

    <button type="button" class="ss-entry" title="查看六种创作启动入口与启动分析" @click="store.drawers.entry = true">
      <AppIcon name="spark" :size="13" />
      {{ store.doc.work.entryLabel }}
      <span aria-hidden="true">⌄</span>
    </button>

    <span class="ss-topbar-divider" aria-hidden="true" />

    <button type="button" class="ss-progress-widget" title="查看九个创作阶段的完成百分比" @click="store.drawers.progress = true">
      <span class="ss-progress-label">创作进度 <b>{{ store.overall }}%</b></span>
      <span class="ss-segbar" aria-hidden="true">
        <i v-for="stage in store.stages" :key="stage.key" :class="segmentClass(stage)" :title="`${stage.label} ${stage.percent}%`" />
      </span>
      <span class="ss-current-stage">
        <small>当前阶段</small>
        <b>{{ store.currentStage.label }} · {{ store.currentStage.percent }}%</b>
      </span>
    </button>

    <span class="ss-save-state" :class="{ 'is-dirty': store.dirty, 'is-saving': store.saving }">
      <i aria-hidden="true" />
      {{ saveText }}
    </span>
    <span class="ss-auto-hint">自动保存 30 秒</span>

    <div class="ss-top-actions">
      <AppButton size="sm" variant="ghost" icon="panel" class="ss-ai-toggle" @click="store.aiOpen = !store.aiOpen">
        编剧助手
      </AppButton>
      <AppButton size="sm" variant="secondary" icon="save" :loading="store.saving" :disabled="!store.dirty" @click="store.save('manual')">
        保存
      </AppButton>
      <AppButton size="sm" variant="secondary" icon="history" @click="openVersion">版本</AppButton>
      <AppButton size="sm" variant="secondary" icon="review" @click="openReview">审核</AppButton>
      <AppButton
        size="sm"
        :variant="store.gate.ready ? 'primary' : 'secondary'"
        icon="lock"
        :title="store.gate.ready ? '进入定稿交付' : '查看定稿门禁与缺口'"
        @click="openFinalize"
      >
        定稿
      </AppButton>
    </div>
  </header>
</template>

<script setup lang="ts">
/** 顶部作品操作栏：作品名、创作入口、九阶段进度、保存状态、版本 / 审核 / 定稿入口。 */
import { computed, ref, watch } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import type { StageProgress } from '../../../../domain/creation/types'

const store = useCreationStudioStore()
const title = ref(store.doc.work.title)

watch(
  () => store.doc.work.title,
  (value) => {
    title.value = value
  },
)

const saveText = computed(() => {
  if (store.saving) return '保存中…'
  if (store.dirty) return `有未保存改动 · ${store.autoSeconds} 秒后自动保存`
  return `已保存 · ${store.savedAt}`
})

function segmentClass(stage: StageProgress): string {
  if (stage.percent >= 100) return 'is-done'
  if (stage.key === store.currentStage.key) return 'is-now'
  return 'is-todo'
}

function commitTitle() {
  store.updateTitle(title.value)
  title.value = store.doc.work.title
}

function openVersion() {
  store.selectModule('manage')
  store.drawers.version = true
}

function openReview() {
  store.selectModule('review')
  store.reviewEpisode = store.episodeNo
  store.reviewScope = 'episode'
  store.drawers.review = true
}

function openFinalize() {
  store.selectModule('deliver')
  store.drawers.finalize = true
}
</script>
