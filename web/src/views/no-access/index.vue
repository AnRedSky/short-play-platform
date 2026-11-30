<template>
  <section class="page">
    <PageHeader kicker="ACCESS / DENIED" title="当前账号无权访问该页面" :desc="`目标路径 ${fromPath} 需要权限 ${needed}；当前账号 ${session.name} 不具备。`">
      <HeadActions>
        <button class="btn" @click="$router.push('/workspace/home')">回工作台</button>
      </HeadActions>
    </PageHeader>

    <div class="card" style="max-width: 560px">
      <div class="card-head"><h3 class="card-title">权限由角色决定</h3><span class="card-sub">请联系企业管理员调整角色或项目授权</span></div>
      <div class="list-row">
        <span class="k">当前账号</span>
        <span class="v">{{ session.name }} · {{ session.roleName }}</span>
      </div>
      <div class="list-row">
        <span class="k">缺少权限</span>
        <span class="v">{{ needed || '—' }}</span>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useSessionStore } from '../../stores/session'
import PageHeader from '../../components/ui/PageHeader.vue'
import HeadActions from '../../components/ui/HeadActions.vue'

const route = useRoute()
const session = useSessionStore()

const fromPath = computed(() => String(route.query.from || '/workspace/home'))
const needed = computed(() => String(route.query.need || ''))
</script>
