<template>
  <section class="setting-section" aria-label="外观设置">
    <p class="group-title">界面主题</p>
    <div class="theme-grid" role="radiogroup" aria-label="界面主题">
      <button
        v-for="option in themes"
        :key="option.value"
        type="button"
        class="theme-card"
        :class="{ 'is-active': prefs.theme === option.value }"
        role="radio"
        :aria-checked="prefs.theme === option.value"
        @click="prefs.setTheme(option.value)"
      >
        <span class="theme-preview" :class="`is-${option.value}`" aria-hidden="true">
          <span class="preview-side"></span>
          <span class="preview-main">
            <span class="preview-bar"></span>
            <span class="preview-line is-long"></span>
            <span class="preview-line"></span>
            <span class="preview-chip"></span>
          </span>
        </span>
        <span class="theme-copy">
          <b>{{ option.name }}</b>
          <small>{{ option.hint }}</small>
        </span>
        <span class="theme-check" :class="{ 'is-on': prefs.theme === option.value }" aria-hidden="true">
          <AppIcon v-if="prefs.theme === option.value" name="check" :size="14" />
        </span>
      </button>
    </div>
    <p class="theme-note">
      当前使用「{{ prefs.theme === 'light' ? '亮色' : '暗色' }}」主题，切换后会立即应用到导航、页面、弹层与表单；选择保存在本机浏览器，下次打开自动恢复。
    </p>

    <p class="group-title">动效偏好</p>
    <div class="rows">
      <div class="row">
        <div class="row-main">
          <div class="row-label">降低动效</div>
          <p class="row-desc">关闭导航、抽屉与弹层的过渡动画，改为即时切换，适合对动效敏感的使用者。</p>
        </div>
        <button
          type="button"
          class="switch"
          role="switch"
          :aria-checked="prefs.reduceMotion"
          aria-label="降低动效"
          :class="{ 'is-on': prefs.reduceMotion }"
          @click="prefs.setReduceMotion(!prefs.reduceMotion)"
        >
          <span class="switch-knob"></span>
        </button>
      </div>
      <div class="row">
        <div class="row-main">
          <div class="row-label">主题与动效存储</div>
          <p class="row-desc">两项偏好都写入本机浏览器，不随账号同步；换设备后需要重新选择。</p>
        </div>
        <div class="row-value">本机浏览器</div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import AppIcon from '../ds/AppIcon.vue'
import { usePreferencesStore, type ThemeMode } from '../../stores/preferences'

const prefs = usePreferencesStore()

const themes: Array<{ value: ThemeMode; name: string; hint: string }> = [
  { value: 'light', name: '亮色', hint: '白底深字，适合明亮环境与投屏演示' },
  { value: 'dark', name: '暗色', hint: '深底高对比，适合长时间审片与剪辑' },
]
</script>

<style scoped>
.group-title {
  margin: 8px 0 0;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--ds-text-muted);
}

.group-title:first-child {
  margin-top: 0;
}

.theme-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.theme-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 10px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
  text-align: left;
  cursor: pointer;
  transition:
    border-color var(--motion-fast) var(--ease-out),
    background var(--motion-fast) var(--ease-out),
    box-shadow var(--motion-fast) var(--ease-out);
}

.theme-card:hover {
  border-color: var(--ds-border-strong);
  background: var(--ds-surface-3);
}

.theme-card.is-active {
  border-color: var(--ds-interactive);
  box-shadow: 0 0 0 2px var(--ds-focus-ring);
}

.theme-card:focus-visible {
  outline: 2px solid var(--ds-interactive);
  outline-offset: 2px;
}

.theme-preview {
  display: grid;
  grid-template-columns: 26% minmax(0, 1fr);
  height: 96px;
  overflow: hidden;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: #f6f7f9;
}

.theme-preview.is-dark {
  background: #0b0e13;
}

.preview-side {
  background: #ffffff;
  border-right: 1px solid #e1e6ed;
}

.theme-preview.is-dark .preview-side {
  background: #0a0d11;
  border-right-color: #2a313c;
}

.preview-main {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px;
}

.preview-bar {
  width: 100%;
  height: 9px;
  border-radius: 3px;
  background: #eee8df;
}

.theme-preview.is-dark .preview-bar {
  background: #1e242e;
}

.preview-line {
  width: 62%;
  height: 6px;
  border-radius: 3px;
  background: #dce2e9;
}

.preview-line.is-long {
  width: 86%;
  background: #c7d0db;
}

.theme-preview.is-dark .preview-line {
  background: #2a313c;
}

.theme-preview.is-dark .preview-line.is-long {
  background: #39424f;
}

.preview-chip {
  width: 42px;
  height: 14px;
  margin-top: auto;
  border-radius: 999px;
  background: #a34a12;
}

.theme-preview.is-dark .preview-chip {
  background: #f0a35e;
}

.theme-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.theme-copy b {
  font-size: 13px;
  color: var(--ds-text-primary);
}

.theme-copy small {
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ds-text-muted);
}

.theme-check {
  position: absolute;
  top: 16px;
  right: 16px;
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border: 1px solid var(--ds-border-strong);
  border-radius: 50%;
  background: var(--ds-surface-1);
  color: var(--ds-on-interactive);
}

.theme-check.is-on {
  border-color: var(--ds-interactive);
  background: var(--ds-interactive);
}

.theme-note {
  margin: 10px 0 0;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--ds-text-muted);
}

.rows {
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-2);
  overflow: hidden;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 12px 16px;
  border-top: 1px solid var(--ds-border);
}

.row:first-child {
  border-top: 0;
}

.row-main {
  min-width: 0;
}

.row-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--ds-text-primary);
}

.row-desc {
  margin: 3px 0 0;
  max-width: 58ch;
  font-size: 12px;
  line-height: 1.65;
  color: var(--ds-text-muted);
}

.row-value {
  flex: none;
  font-size: 12.5px;
  color: var(--ds-text-secondary);
  text-align: right;
}

.switch {
  position: relative;
  width: 42px;
  height: 24px;
  flex: none;
  padding: 0;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-3);
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out);
}

.switch:focus-visible {
  outline: 2px solid var(--ds-interactive);
  outline-offset: 2px;
}

.switch.is-on {
  border-color: var(--ds-interactive);
  background: var(--ds-interactive);
}

.switch-knob {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 18px;
  height: 18px;
  border-radius: var(--radius-pill);
  background: var(--ds-text-secondary);
  transition:
    transform var(--motion-nav) var(--ease-out),
    background var(--motion-fast) var(--ease-out);
}

.switch.is-on .switch-knob {
  transform: translateX(18px);
  background: var(--ds-on-interactive);
}

@media (max-width: 720px) {
  .theme-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .row {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }
}
</style>
