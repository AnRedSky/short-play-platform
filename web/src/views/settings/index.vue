<template>
  <AppPage
    context="系统 · 设置"
    title="设置"
    description="个人信息、账号安全、模型配置与系统偏好。左侧切换分类，右侧逐项调整；顶栏头像也能直接唤起同一套浮层设置。"
  >
    <template #actions>
      <AppButton icon="index" @click="indexOpen = true">打开功能索引</AppButton>
    </template>

    <SettingsPanel variant="page" @close="closePage" @navigate="go" />

    <AppIndexDrawer :open="indexOpen" @close="indexOpen = false" />
  </AppPage>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import AppPage from '../../components/ds/AppPage.vue'
import AppButton from '../../components/ds/AppButton.vue'
import AppIndexDrawer from '../../layouts/AppIndexDrawer.vue'
import SettingsPanel from '../../components/settings/SettingsPanel.vue'

const router = useRouter()
const indexOpen = ref(false)

/** 独立页面只是兜底入口：优先回到进入设置前的页面，直接打开时退回首页。 */
function closePage() {
  if (window.history.state?.back) router.back()
  else router.push('/home')
}

function go(path: string) {
  void router.push(path)
}
</script>
