<template>
  <section class="status-strip" aria-label="关键状态">
    <div v-for="item in items" :key="item.label" class="status-cell">
      <span class="status-label">{{ item.label }}</span>
      <div class="status-value" :class="{ 'is-text': !isNumeric(item.value) }">{{ item.value }}<small v-if="item.unit">{{ item.unit }}</small></div>
      <div class="status-hint">{{ item.hint || '' }}</div>
    </div>
  </section>
</template>

<script setup lang="ts">
defineProps<{ items: Array<{ label: string; value: string | number; unit?: string; hint?: string }> }>()

/** 「通过」「按项目汇总」这类结论值不能按 28px 数字排版，否则一行只剩两个字。 */
function isNumeric(value: string | number) {
  return typeof value === 'number' || /^[¥$]?\d/.test(String(value ?? '').trim())
}
</script>
