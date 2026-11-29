<template>
  <div class="layout">
    <header class="header">
      <div class="header-inner">
        <router-link class="brand" :to="{ name: 'projects' }">
          <span class="brand-mark"><el-icon :size="20"><Box /></el-icon></span>
          <span>三维重建工作台</span>
        </router-link>
        <div class="account">
          <el-tag v-if="mockMode" type="info" effect="plain">模拟模式</el-tag>
          <span v-if="auth.user?.username" class="user" :title="auth.user.username">{{ auth.user.username }}</span>
          <el-button text @click="onLogout">退出登录</el-button>
        </div>
      </div>
    </header>
    <main class="main">
      <router-view v-slot="{ Component, route }">
        <component :is="Component" :key="route.path" />
      </router-view>
    </main>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Box } from '@element-plus/icons-vue'
import { api } from '../api/client'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const mockMode = ref(false)

onMounted(async () => {
  try {
    const { data } = await api.get('/health', { timeout: 2500 })
    mockMode.value = data.recon_mode === 'mock'
  } catch {
    // Optional mode indicator. Each view reports failures for its own data.
  }
})

function onLogout() {
  auth.logout()
  router.push({ name: 'login' })
}
</script>

<style scoped>
.layout { min-height: 100vh; }
.header { border-bottom: 1px solid var(--workspace-line); background: #fff; }
.header-inner {
  max-width: 1536px;
  min-height: 68px;
  padding: 10px clamp(14px, 3vw, 38px);
  margin-inline: auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.brand, .account { display: flex; align-items: center; gap: 10px; }
.brand { text-decoration: none; color: var(--workspace-ink); font-size: 16px; font-weight: 750; }
.brand-mark { display: grid; place-items: center; flex: 0 0 34px; height: 34px; border-radius: 9px; background: var(--workspace-dark); color: #d4eddd; }
.account { min-width: 0; }
.user { max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; color: var(--workspace-muted); }
.main { max-width: 1536px; margin-inline: auto; padding: clamp(16px, 3vw, 36px) clamp(14px, 3vw, 38px) 48px; }
@media (max-width: 500px) {
  .account { gap: 4px; }
  .user { display: none; }
  .brand { font-size: 14px; }
  .account :deep(.el-button) { padding-inline: 6px; }
}
</style>
