<template>
  <aside class="ss-nav" aria-label="创作导航">
    <header class="ss-nav-head">
      <span class="ss-nav-kicker">剧本创作台</span>
      <span class="ss-nav-title">创作导航</span>
      <span class="ss-nav-sub">{{ store.doc.work.episodeCount }} 集 · {{ shortGenre }}</span>
    </header>

    <template v-for="group in groups" :key="group.label">
      <span class="ss-nav-group">{{ group.label }}</span>
      <button
        v-for="item in group.items"
        :key="item.key"
        type="button"
        class="ss-nav-item"
        :class="itemClass(item.key)"
        :aria-current="store.moduleKey === item.key ? 'page' : undefined"
        @click="store.selectModule(item.key)"
      >
        <span class="ss-nav-ico"><AppIcon :name="item.icon" :size="15" /></span>
        <span class="ss-nav-text">
          <b>{{ item.label }}</b>
          <small>{{ store.moduleNote(item.key) || item.hint }}</small>
        </span>
        <span class="ss-nav-mark">{{ markText(item.key) }}</span>
      </button>
    </template>

    <footer class="ss-nav-foot">
      <div class="ss-nav-foot-row">
        <span>整体进度</span>
        <b>{{ store.overall }}%</b>
      </div>
      <div class="ss-bar" aria-hidden="true"><i :style="{ width: `${store.overall}%` }" /></div>
      <small>{{ store.pending.length }} 项待完成 · {{ store.series?.status === '通过' ? '全剧已审' : '全剧待审' }}</small>
    </footer>
  </aside>
</template>

<script setup lang="ts">
/** 左侧创作导航：十一个模块按「总览 / 创作准备 / 故事构建 / 剧本写作 / 审核交付 / 记录」分组。 */
import { computed } from 'vue'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { MODULES, type ModuleKey } from '../../../../domain/creation/types'

const store = useCreationStudioStore()

const groups = computed(() => {
  const map = new Map<string, typeof MODULES>()
  for (const item of MODULES) {
    const list = map.get(item.group) ?? []
    list.push(item)
    map.set(item.group, list)
  }
  return [...map.entries()].map(([label, items]) => ({ label, items }))
})

const shortGenre = computed(() => store.doc.work.genre.split(' / ')[0])

function itemClass(key: ModuleKey) {
  const percent = store.modulePercent(key)
  return {
    'is-active': store.moduleKey === key,
    'is-done': percent >= 100,
    'is-doing': percent > 0 && percent < 100,
  }
}

function markText(key: ModuleKey): string {
  const percent = store.modulePercent(key)
  if (key === 'manage') return `${store.doc.versions.length}`
  if (percent >= 100) return '✓'
  if (percent <= 0) return '—'
  return `${percent}%`
}
</script>
