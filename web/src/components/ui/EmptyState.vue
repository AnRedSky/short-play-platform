<template>
  <div class="empty" :class="{ compact }">
    <div v-if="icon" class="empty-icon" aria-hidden="true">{{ icon }}</div>
    <b>{{ title }}</b>
    <p v-if="desc">{{ desc }}</p>
    <div v-if="$slots.default" class="empty-actions"><slot /></div>
  </div>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    title: string
    desc?: string
    icon?: string
    compact?: boolean
  }>(),
  { desc: '', icon: '', compact: false },
)
</script>

<style scoped>
.empty-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-1);
  flex-wrap: wrap;
}
</style>
