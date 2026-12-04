<template>
  <section class="page">
    <PageHeader kicker="OPS / CONFIG" title="平台配置" desc="参数、保留策略、适配器与备份在一处治理；改动留审计并按版本生效。">
      <HeadActions>
        <button class="btn" @click="$router.push('/ops/overview')">返回总览</button>
      </HeadActions>
    </PageHeader>

    <div class="spec-grid" style="grid-template-columns: minmax(0, 1.3fr) minmax(320px, 1fr)">
      <div style="display: grid; gap: 14px">
        <div class="card">
          <div class="card-head"><h3 class="card-title">平台参数</h3><span class="card-sub">{{ config.platformConfig?.length ?? 0 }} 项 · 需 platform.config 权限</span></div>
          <DataTable :columns="[{ key: 'key', label: '参数' }, { key: 'value', label: '取值' }, { key: 'note', label: '说明' }]" :rows="platformRows" row-key="key" :error="loadError" @retry="load" />
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">模型适配器</h3></div>
          <DataTable
            :columns="[
              { key: 'name', label: '适配器', mono: true },
              { key: 'cap', label: '能力' },
              { key: 'vendor', label: '提供方' },
              { key: 'version', label: '版本' },
              { key: 'contract', label: '契约' },
              { key: 'status', label: '状态', pill: true },
            ]"
            :rows="config.adapters || []"
            row-key="name"
            :error="loadError"
            @retry="load"
            wide
            empty-title="还没有适配器登记"
            empty-hint="适配器由后端启动自检登记；确认后端已启动后刷新本页，仍未出现就到「能力字典与适配器」核对是否已登记。"
          />
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">数据保留</h3></div>
          <DataTable :columns="[{ key: 'object', label: '对象' }, { key: 'period', label: '保留期' }, { key: 'action', label: '到期动作' }, { key: 'note', label: '说明' }]" :rows="config.retention || []" row-key="object" :error="loadError" @retry="load" empty-title="还没有保留策略" empty-hint="保留策略随平台配置下发；若平台参数已读到而这里是空表，说明后端未配置保留项，需要补配置后重启服务。" />
        </div>
      </div>

      <aside class="spec-side">
        <div class="card">
          <div class="card-head"><h3 class="card-title">存储水位</h3></div>
          <dl class="kv-lite">
            <dt>总量 / 已用</dt><dd>{{ storage.total }} / {{ storage.used }}</dd>
            <dt>正式资产</dt><dd>{{ storage.formal }}</dd>
            <dt>临时素材</dt><dd>{{ storage.temp }}</dd>
            <dt>审计与日志</dt><dd>{{ storage.audit }}</dd>
            <dt>备份策略</dt><dd>{{ storage.backup }}</dd>
            <dt>校验失败</dt><dd>{{ storage.checksumFail }} 个</dd>
          </dl>
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">最近备份</h3></div>
          <div v-for="item in config.backups || []" :key="item.target" class="list-row">
            <span class="k">{{ item.target }} · {{ item.size }}</span>
            <span class="v"><StatusPill :status="item.result" /> {{ item.at }}</span>
          </div>
        </div>
      </aside>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { describeError } from '../../../api/errors'
import { opsApi } from '../../../services/ops'
import type { Row } from '../../../services/types.ts'
import { useSessionStore } from '../../../stores/session'
import { localizeSizeUnit } from '../../../composables/fileSize'
import PageHeader from '../../../components/ui/PageHeader.vue'
import HeadActions from '../../../components/ui/HeadActions.vue'
import DataTable from '../../../components/ui/DataTable.vue'
import StatusPill from '../../../components/ui/StatusPill.vue'

const session = useSessionStore()
const config = ref<Row>({})
/** 配置读取失败的说明：空白配置与读取失败在界面上必须能分辨。 */
const loadError = ref('')

const storage = computed<Record<string, string>>(() => config.value.storage || {})

/** 参数取值里的体积单位是英文缩写，与全站口径统一说成中文，数字不动。 */
const platformRows = computed<Row[]>(() => {
  const rows = (config.value.platformConfig ?? []) as Row[]
  return rows.map((row) => ({ ...row, value: localizeSizeUnit(String(row.value ?? '')) }))
})

async function load() {
  loadError.value = ''
  try {
    config.value = await opsApi.config()
  } catch (cause) {
    loadError.value = describeError(cause)
    return
  }
  if (!session.can('platform.config')) {
    config.value.platformConfig = []
  }
}

onMounted(load)
</script>
