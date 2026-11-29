<template>
  <AppDrawer
    :open="store.drawers.progress"
    title="创作进度"
    subtitle="九个阶段由已有内容实时推导；点击任一阶段可跳到对应工作模块。"
    @close="store.drawers.progress = false"
  >
    <div class="ss-progress-total">
      <strong>{{ store.overall }}<small>%</small></strong>
      <span>
        当前阶段：{{ store.currentStage.label }}<br />
        {{ store.doc.work.episodeCount }} 集 · {{ store.doc.scenes.length }} 场 · {{ store.pending.length }} 项待完成
      </span>
    </div>

    <div class="ss-stage-list">
      <button
        v-for="(stage, index) in store.stages"
        :key="stage.key"
        type="button"
        class="ss-stage-row"
        :aria-label="`查看${stage.label}对应模块`"
        @click="jump(stage.module)"
      >
        <span class="ss-stage-no">{{ String(index + 1).padStart(2, '0') }}</span>
        <div class="ss-stage-main">
          <div class="ss-stage-head">
            <b>{{ stage.label }}</b>
            <span class="ss-mono">{{ stage.percent }}%</span>
          </div>
          <div class="ss-bar" aria-hidden="true"><i :style="{ width: `${stage.percent}%` }" /></div>
          <small>{{ stage.note }}</small>
        </div>
      </button>
    </div>

    <div class="ss-drawer-links">
      <button type="button" class="ss-link" @click="jump('episode')">查看分集规划</button>
      <button type="button" class="ss-link" @click="jump('script')">继续写分集剧本</button>
      <button type="button" class="ss-link" @click="jump('review')">进入审核</button>
    </div>
  </AppDrawer>
</template>

<script setup lang="ts">
/** 创作进度抽屉：九阶段百分比、当前阶段与缺口，可直接跳到对应模块。 */
import AppDrawer from '../../../../components/ui/AppDrawer.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import type { ModuleKey } from '../../../../domain/creation/types'

const store = useCreationStudioStore()

function jump(module: ModuleKey) {
  store.selectModule(module)
  store.drawers.progress = false
}
</script>
