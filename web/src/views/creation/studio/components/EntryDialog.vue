<template>
  <AppDrawer
    :open="store.drawers.entry"
    title="创作启动入口"
    subtitle="六种入口只决定起点，进入后共用同一工作台；已有成果会被识别，不重复录入。"
    @close="store.drawers.entry = false"
  >
    <div class="ss-entry-grid">
      <button
        v-for="entry in ENTRIES"
        :key="entry.key"
        type="button"
        class="ss-entry-card"
        :class="{ 'is-on': store.doc.work.entry === entry.key }"
        @click="switchEntry(entry.key, entry.label)"
      >
        <div class="ss-entry-card-head">
          <span class="ss-entry-icon"><AppIcon :name="entry.icon" :size="16" /></span>
          <span class="ss-entry-label">{{ entry.label }}</span>
          <span class="ss-pill" :class="store.doc.work.entry === entry.key ? 'is-ok' : 'is-mute'">
            {{ store.doc.work.entry === entry.key ? '当前入口' : entry.badge }}
          </span>
        </div>
        <p class="ss-entry-audience">{{ entry.audience }}</p>
        <dl class="ss-entry-meta">
          <dt>输入</dt><dd>{{ entry.inputs }}</dd>
          <dt>产出</dt><dd>{{ entry.outputs }}</dd>
        </dl>
        <p v-if="store.doc.work.entry === entry.key" class="ss-entry-missing">
          已具备：故事方案、人物、剧情、{{ store.doc.episodes.length }} 集规划、{{ store.doc.scenes.length }} 场剧本
        </p>
        <p v-else class="ss-faint">切换入口不会清空已有内容，只改变推荐起点。</p>
      </button>
    </div>

    <section class="ss-entry-analysis">
      <div class="ss-section-title">进入工作台后的三步启动分析</div>
      <ol class="ss-entry-steps">
        <li>
          <b>识别已有成果</b>
          <span>读取本作品已填写的构思、方案、人物、剧情、分集与场次，标记为已具备。</span>
        </li>
        <li>
          <b>定位缺失内容</b>
          <span>
            {{ missing.length ? `当前入口下仍缺：${missing.join('、')}。` : '当前入口所需内容已齐，可直接进入审核与定稿。' }}
          </span>
        </li>
        <li>
          <b>生成个性化计划</b>
          <span>
            依据缺失项推荐下一步：{{ recommendations }}。你也可以自由选择任意模块，系统自动识别依赖。
          </span>
        </li>
      </ol>
    </section>
  </AppDrawer>
</template>

<script setup lang="ts">
/** 创作入口抽屉：六种启动方式、三步启动分析与入口切换。 */
import { computed } from 'vue'
import AppDrawer from '../../../../components/ui/AppDrawer.vue'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import { ENTRIES, type EntryKey } from '../../../../domain/creation/types'
import { entryMissing } from '../../../../domain/creation/progress'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()

const missing = computed(() => entryMissing(store.doc, store.doc.work.entry))
const recommendations = computed(() =>
  store.nextSteps.map((step) => step.title).slice(0, 3).join('；') || '直接进入分集剧本写作',
)

function switchEntry(key: EntryKey, label: string) {
  if (store.doc.work.entry === key) return
  store.setEntry(key)
  ui.toast(`已切换到「${label}」，创作计划按新入口重排`, 'ok')
}
</script>
