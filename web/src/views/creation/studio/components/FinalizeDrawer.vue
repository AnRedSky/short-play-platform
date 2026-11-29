<template>
  <AppDrawer
    :open="store.drawers.finalize"
    :title="store.doc.work.locked ? '正式剧本版本' : '定稿交付'"
    subtitle="定稿门禁通过后锁定为正式剧本版本，并自动提取人物、场景、道具、服装需求，交接到素材资产生产工作台。"
    @close="store.drawers.finalize = false"
  >
    <div class="ss-final-state" :class="store.doc.work.locked ? 'is-locked' : store.gate.ready ? 'is-ready' : 'is-blocked'">
      <span class="ss-final-icon"><AppIcon :name="store.doc.work.locked ? 'lock' : 'deliver'" :size="18" /></span>
      <div>
        <b v-if="store.doc.work.locked">已定稿 · {{ store.doc.work.id }}</b>
        <b v-else-if="store.gate.ready">四项前置门禁已通过，可以定稿</b>
        <b v-else>还差 {{ blocked.length }} 项门禁</b>
        <small>
          {{
            store.doc.work.locked
              ? store.doc.work.handoff === '已交接'
                ? '正式剧本与生产需求已交接，创作阶段结束'
                : '正式剧本已锁定，等待交接至生产工作台'
              : '审核通过后才可锁定；锁定前所有改动仍可编辑'
          }}
        </small>
      </div>
    </div>

    <div class="ss-gate-list">
      <div
        v-for="item in store.gate.items"
        :key="item.key"
        class="ss-gate-row"
        :class="{ 'is-pass': item.passed, 'is-pending': item.key === 'version' && !item.passed }"
      >
        <span class="ss-gate-mark">{{ item.passed ? '✓' : item.key === 'version' ? '○' : '×' }}</span>
        <div class="ss-gate-main">
          <b>{{ item.label }}</b>
          <small>{{ item.note }}</small>
        </div>
        <button
          v-if="!item.passed && item.key !== 'version'"
          type="button"
          class="ss-mini-btn"
          @click="goFix(item.key)"
        >
          去处理
        </button>
      </div>
    </div>

    <div class="ss-require">
      <div class="ss-section-title">生产需求提取（自动，只读）</div>
      <div class="ss-require-grid">
        <div v-for="item in requirements" :key="item.label" class="ss-require-item">
          <b>{{ item.count }}</b>
          <span>{{ item.label }}</span>
          <small>{{ item.note }}</small>
        </div>
      </div>
      <p class="ss-faint">
        提取口径：出场人物、场次地点、状态变更里的道具与造型。剧本阶段只定义需求，不生成任何视觉或声音素材。
      </p>
    </div>

    <div class="ss-final-actions">
      <AppButton
        v-if="!store.doc.work.locked"
        variant="primary"
        icon="lock"
        :disabled="!store.gate.ready || store.saving"
        :loading="store.saving"
        @click="finalize"
      >
        {{ store.gate.ready ? '定稿并锁定正式版本' : `定稿锁定（还差 ${blocked.length} 项）` }}
      </AppButton>
      <template v-else>
        <AppButton variant="primary" icon="deliver" :disabled="store.doc.work.handoff === '已交接'" @click="handoff">
          {{ store.doc.work.handoff === '已交接' ? '已完成交接' : '交接至生产工作台' }}
        </AppButton>
        <AppButton variant="secondary" icon="save" @click="exportRequirements">导出生产需求</AppButton>
      </template>
    </div>

    <div v-if="store.doc.work.locked" class="ss-final-note">
      正式版本：{{ store.currentVersion?.label }} · {{ store.currentVersion?.at }} · 只读
    </div>
  </AppDrawer>
</template>

<script setup lang="ts">
/** 定稿抽屉：四项前置门禁 + 正式版本结果、生产需求提取、定稿锁定与交接。 */
import { computed } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import AppDrawer from '../../../../components/ui/AppDrawer.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'
import type { ModuleKey } from '../../../../domain/creation/types'

const store = useCreationStudioStore()
const ui = useUiStore()

const blocked = computed(() => store.gate.items.filter((item) => !item.passed && item.key !== 'version'))
const locations = computed(() => [...new Set(store.doc.scenes.map((scene) => scene.location))])
const props = computed(() => [...new Set(store.doc.statuses.filter((state) => state.targetType === '道具').map((state) => state.target))])
const costumes = computed(() => store.doc.statuses.filter((state) => state.change.includes('换装')).length)
const requirements = computed(() => [
  { label: '人物', count: store.doc.cast.length, note: `${store.doc.cast.filter((item) => item.status === '已确认').length} 人已确认` },
  { label: '场景', count: locations.value.length, note: `${store.doc.scenes.length} 个场次复用` },
  { label: '道具', count: props.value.length, note: props.value.slice(0, 2).join('、') || '待提取' },
  { label: '服装造型', count: Math.max(1, costumes.value), note: `${store.doc.statuses.length} 条状态变更` },
])

const FIX_MODULE: Record<string, ModuleKey> = {
  script: 'script',
  'episode-review': 'review',
  'series-review': 'review',
  continuity: 'state',
}

function goFix(key: string) {
  const target = FIX_MODULE[key]
  if (!target) return
  store.applyNextStep(target, key === 'continuity' ? 'fix-state' : key.startsWith('episode') ? 'fix-review' : 'series-review')
  store.drawers.finalize = false
}

async function finalize() {
  const ok = await ui.confirm(
    '定稿并锁定',
    `将《${store.doc.work.title}》锁定为正式剧本版本，版本进入只读，并提取人物、场景、道具、服装需求。定稿后仍可在版本管理中查看历史。`,
    false,
  )
  if (!ok) return
  const done = await store.finalizeScript()
  ui.toast(done ? '已定稿，正式剧本版本已生成' : '门禁未通过，定稿被阻止', done ? 'ok' : 'bad')
}

async function handoff() {
  await store.handoff()
  ui.toast('生产需求已交接至素材资产生产工作台', 'ok')
}

function exportRequirements() {
  const payload = {
    work: `${store.doc.work.title}（${store.doc.work.id}）`,
    episodes: store.doc.work.episodeCount,
    cast: store.doc.cast.map((member) => ({ name: member.name, role: member.role, identity: member.identity })),
    locations: locations.value,
    props: props.value,
    costumeChanges: costumes.value,
    lockedVersion: store.currentVersion?.id ?? '',
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = `${store.doc.work.title}-生产需求.json`
  link.click()
  URL.revokeObjectURL(link.href)
  ui.toast('生产需求已导出为 JSON，可随正式剧本交接', 'ok')
}
</script>
