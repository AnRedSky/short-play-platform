<template>
  <AppDrawer
    :open="store.drawers.version"
    title="版本管理"
    subtitle="重要修改保留历史版本；恢复只覆盖内容，工作身份、版本台账与日志保留。"
    @close="store.drawers.version = false"
  >
    <div class="ss-version-save">
      <input
        v-model="note"
        class="ss-input"
        maxlength="40"
        placeholder="给这次手动版本写一句说明，例如：第 3 集结尾改成录音笔"
        aria-label="手动保存版本说明"
        @keydown.enter.prevent="saveVersion"
      />
      <AppButton size="sm" variant="primary" icon="save" :loading="store.saving" @click="saveVersion">保存版本</AppButton>
    </div>

    <div class="ss-version-list">
      <article v-for="version in store.versions" :key="version.id" class="ss-version-row" :class="{ 'is-current': version.current }">
        <div class="ss-version-head">
          <b>{{ version.label }}</b>
          <span class="ss-pill" :class="version.current ? 'is-ok' : 'is-mute'">{{ version.kind }}</span>
        </div>
        <div class="ss-version-meta">{{ version.id }} · {{ version.at }} · {{ version.by }} · {{ version.size }}</div>
        <p class="ss-version-note">{{ version.note }}</p>
        <div class="ss-version-actions">
          <span class="ss-faint">{{ version.snapshot ? '含内容快照' : '无内容快照' }}</span>
          <button
            type="button"
            class="ss-mini-btn"
            :disabled="version.current || !version.snapshot || store.saving"
            @click="restore(version.id, version.label)"
          >
            {{ version.current ? '当前版本' : '恢复此版本' }}
          </button>
        </div>
      </article>
    </div>

    <p class="ss-drawer-tip">
      定稿锁定的版本为正式剧本版本，恢复历史版本前会再次确认；恢复后仍可在创作管理里查看变更轨迹。
    </p>
  </AppDrawer>
</template>

<script setup lang="ts">
/** 版本抽屉：手动保存版本、历史版本列表与恢复。 */
import { ref } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import AppDrawer from '../../../../components/ui/AppDrawer.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()
const note = ref('')

async function saveVersion() {
  await store.createVersion(note.value.trim() || '手动保存版本')
  note.value = ''
  ui.toast('已保存为新版本，可在列表中恢复', 'ok')
}

async function restore(id: string, label: string) {
  const ok = await ui.confirm('恢复历史版本', `将用「${label}」的快照覆盖当前内容，当前未保存的改动会丢失。`, true)
  if (!ok) return
  const done = await store.restoreVersion(id)
  ui.toast(done ? `已恢复到「${label}」` : '该版本没有可恢复的内容快照', done ? 'ok' : 'bad')
}
</script>
