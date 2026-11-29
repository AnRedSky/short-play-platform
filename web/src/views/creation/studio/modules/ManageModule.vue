<template>
  <div class="ss-board">
    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />版本台账</div>
          <p class="ss-card-sub">自动保存不生成版本；手动保存、审核快照与定稿锁定才进入台账。</p>
        </div>
        <div class="ss-row">
          <AppButton size="sm" variant="secondary" icon="save" @click="store.drawers.version = true">保存 / 恢复版本</AppButton>
          <button type="button" class="ss-mini-btn" @click="reset">重置演示数据</button>
        </div>
      </div>
      <div class="mg-versions">
        <article v-for="version in store.versions" :key="version.id" class="mg-version" :class="{ 'is-current': version.current }">
          <div class="mg-version-head">
            <b>{{ version.label }}</b>
            <span class="ss-pill" :class="version.kind === '定稿锁定' ? 'is-accent' : version.current ? 'is-ok' : 'is-mute'">{{ version.kind }}</span>
          </div>
          <div class="mg-version-meta">{{ version.id }} · {{ version.at }} · {{ version.by }}</div>
          <p>{{ version.note }}</p>
          <div class="mg-version-foot">
            <span class="ss-faint">{{ version.size }} · {{ version.snapshot ? '含快照' : '无快照' }}</span>
            <button type="button" class="ss-mini-btn" @click="store.drawers.version = true">查看</button>
          </div>
        </article>
      </div>
    </section>

    <div class="ss-split">
      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />修改日志</div>
            <p class="ss-card-sub">记录编辑、AI 采纳、审核、版本与恢复；只保留最近 60 条。</p>
          </div>
        </div>
        <div class="mg-filters">
          <button
            v-for="kind in logKinds"
            :key="kind.key"
            type="button"
            class="ss-chip"
            :class="{ 'is-on': logFilter === kind.key }"
            @click="logFilter = kind.key"
          >
            {{ kind.label }}
          </button>
        </div>
        <div class="mg-logs">
          <div v-for="log in filteredLogs" :key="log.id" class="mg-log">
            <span class="mg-log-kind" :class="`is-${log.kind}`">{{ log.kind }}</span>
            <div class="mg-log-main">
              <b>{{ log.target }}</b>
              <p>{{ log.summary }}</p>
              <small>{{ log.at }} · {{ log.actor }}</small>
            </div>
          </div>
        </div>
      </section>

      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />智能生成记录</div>
            <p class="ss-card-sub">采纳才写入正式稿；驳回与候选处置也在右侧候选区留痕。</p>
          </div>
          <span class="ss-tag">{{ store.doc.aiRecords.length }} 条</span>
        </div>
        <div class="mg-ai">
          <div v-for="record in store.doc.aiRecords" :key="record.id" class="mg-ai-row">
            <div class="mg-ai-head">
              <span class="ss-pill" :class="record.adopted ? 'is-ok' : 'is-mute'">{{ record.adopted ? '已采纳' : '已驳回' }}</span>
              <b>{{ record.skill }}</b>
              <span class="ss-faint">{{ record.at }}</span>
            </div>
            <p>{{ record.summary }}</p>
            <small>{{ record.target }} · {{ record.prompt }}</small>
          </div>
        </div>
        <div class="mg-ai-foot">
          <span class="ss-faint">AI 只提供候选；正式稿的每次写入都可由你回滚到历史版本。</span>
          <button type="button" class="ss-mini-btn" @click="store.aiOpen = true">打开候选区</button>
        </div>
      </section>
    </div>

    <section class="ss-card is-quiet">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />创作环境</div>
          <p class="ss-card-sub">本地过渡层保存整份文档；接入后端后这里保持不变，只换数据访问层。</p>
        </div>
      </div>
      <div class="ss-grid-4">
        <div class="ss-kpi"><small>作品编号</small><b class="mg-code">{{ store.doc.work.id }}</b><span>{{ store.doc.work.ratio }} · {{ store.doc.work.duration }}</span></div>
        <div class="ss-kpi"><small>自动保存</small><b class="mg-code">30 秒</b><span>有改动才触发</span></div>
        <div class="ss-kpi"><small>存储键</small><b class="mg-code">本地</b><span>sp_script_studio_v1</span></div>
        <div class="ss-kpi"><small>当前状态</small><b class="mg-code">{{ store.dirty ? '未保存' : '已保存' }}</b><span>{{ store.savedAt }} · 自动保存 {{ store.autoSavedAt }}</span></div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 创作管理：版本台账、修改日志、智能生成记录与本地存储状态。 */
import { computed, ref } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'
import type { LogEntry } from '../../../../domain/creation/types'

const store = useCreationStudioStore()
const ui = useUiStore()
const logFilter = ref<'全部' | LogEntry['kind']>('全部')

const logKinds = [
  { key: '全部' as const, label: '全部' },
  { key: '编辑' as const, label: '编辑' },
  { key: '智能生成' as const, label: '智能' },
  { key: '审核' as const, label: '审核' },
  { key: '版本' as const, label: '版本' },
  { key: '恢复' as const, label: '恢复' },
]

const filteredLogs = computed(() =>
  logFilter.value === '全部' ? store.doc.logs : store.doc.logs.filter((log) => log.kind === logFilter.value),
)

async function reset() {
  const ok = await ui.confirm('重置演示数据', '将清空本地保存的《雨停之前》创作文档，回到初始演示基线；此操作不可撤销。', true)
  if (!ok) return
  await store.resetAll()
  ui.toast('已回到演示基线，版本与日志重新生成', 'info')
}
</script>

<style scoped>
.mg-versions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.mg-version {
  display: grid;
  gap: 3px;
  padding: 8px 9px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
}
.mg-version.is-current { border-color: var(--ds-interactive-line); background: linear-gradient(180deg, var(--ds-interactive-soft), transparent 60%), var(--ds-surface-2); }
.mg-version-head { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.mg-version-head b { font-size: 11px; color: var(--ds-text-primary); }
.mg-version-meta { font-family: var(--mono); font-size: 9px; color: var(--ds-text-disabled); }
.mg-version p { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.mg-version-foot { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.mg-filters { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 7px; }
.mg-logs { display: grid; gap: 2px; }
.mg-log { display: grid; grid-template-columns: 46px minmax(0, 1fr); gap: 7px; padding: 5px 0; border-bottom: 1px solid var(--ds-border); }
.mg-log:last-child { border-bottom: 0; }
.mg-log-kind { align-self: start; font-size: 8.5px; text-align: center; padding: 2px 0; border-radius: 3px; border: 1px solid var(--ds-border); color: var(--ds-text-muted); }
.mg-log-kind.is-审核 { color: var(--ds-warn); border-color: rgba(236, 196, 106, 0.3); }
.mg-log-kind.is-版本, .mg-log-kind.is-恢复 { color: var(--ds-interactive); border-color: var(--ds-interactive-line); }
.mg-log-kind.is-智能生成 { color: var(--ds-info); border-color: rgba(143, 184, 255, 0.3); }
.mg-log-main { display: grid; gap: 1px; }
.mg-log-main b { font-size: 10px; font-weight: 560; color: var(--ds-text-secondary); }
.mg-log-main p { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.mg-log-main small { font-size: 8.5px; color: var(--ds-text-disabled); }
.mg-ai { display: grid; gap: 6px; }
.mg-ai-row { display: grid; gap: 3px; padding-bottom: 5px; border-bottom: 1px dashed var(--ds-border); }
.mg-ai-row:last-child { border-bottom: 0; }
.mg-ai-head { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.mg-ai-head b { font-size: 10.5px; color: var(--ds-text-secondary); }
.mg-ai-row p { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.mg-ai-row small { font-size: 8.5px; color: var(--ds-text-disabled); }
.mg-ai-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 8px; }
.mg-code { font-size: 15px !important; }
@media (max-width: 1360px) {
  .mg-versions { grid-template-columns: minmax(0, 1fr); }
}
</style>
