<template>
  <div class="login-bg">
    <div class="login-shell">
      <section class="workspace-hero login-intro">
        <div class="workspace-kicker">图片三维重建系统</div>
        <h1>从多视角照片<br />到三维模型</h1>
        <p>上传照片、跟踪重建进度，并在浏览器中检查点云、网格与照片贴图。</p>
      </section>
      <el-card class="login-card" shadow="never">
      <h2 class="workspace-heading">进入工作台</h2>
      <el-tabs v-model="tab">
        <el-tab-pane label="登录" name="login">
          <el-form @submit.prevent="onLogin" label-position="top">
            <el-form-item label="用户名">
              <el-input v-model="form.username" placeholder="请输入用户名" data-testid="login-username" />
            </el-form-item>
            <el-form-item label="密码">
              <el-input v-model="form.password" type="password" show-password placeholder="请输入密码" data-testid="login-password" />
            </el-form-item>
            <el-button type="primary" class="submit" :loading="loading" data-testid="login-submit" native-type="submit">登 录</el-button>
          </el-form>
        </el-tab-pane>
        <el-tab-pane label="注册" name="register">
          <el-form @submit.prevent="onRegister" label-position="top">
            <el-form-item label="用户名（≥3 位）">
              <el-input v-model="form.username" placeholder="字母/数字/中文" data-testid="register-username" />
            </el-form-item>
            <el-form-item label="密码（≥6 位）">
              <el-input v-model="form.password" type="password" show-password data-testid="register-password" />
            </el-form-item>
            <el-button type="primary" class="submit" :loading="loading" data-testid="register-submit" native-type="submit">注 册</el-button>
          </el-form>
        </el-tab-pane>
      </el-tabs>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../../stores/auth'
import { errMsg } from '../../api'

const auth = useAuthStore()
const router = useRouter()
const tab = ref('login')
const loading = ref(false)
const form = reactive({ username: '', password: '' })

async function onLogin() {
  if (loading.value) return
  if (!form.username || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await auth.login(form.username, form.password)
    ElMessage.success('登录成功')
    router.push({ name: 'projects' })
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function onRegister() {
  if (loading.value) return
  loading.value = true
  try {
    await auth.register(form.username, form.password)
    ElMessage.success('注册成功，请登录')
    tab.value = 'login'
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-bg { display: grid; place-items: center; min-height: 100dvh; padding: clamp(16px, 5vw, 48px); }
.login-shell { display: grid; grid-template-columns: 1.2fr minmax(320px, 1fr); gap: 12px; width: min(100%, 950px); }
.login-intro { display: flex; flex-direction: column; justify-content: center; min-height: 440px; padding: clamp(26px, 5vw, 60px); }
.login-intro .workspace-kicker { color: #bde4ce; }
.login-intro p { max-width: 25em; }
.login-card { display: flex; align-items: center; }
.login-card :deep(.el-card__body) { width: 100%; padding: clamp(22px, 4vw, 44px); }
.login-card h2 { margin-bottom: 16px; font-size: 25px; }
.submit { width: 100%; }
@media (max-width: 670px) {
  .login-shell { grid-template-columns: minmax(0, 1fr); }
  .login-intro { min-height: 200px; }
  .login-intro h1 br { display: none; }
}
</style>
