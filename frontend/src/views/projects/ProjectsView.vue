<template>
  <div>
    <section class="workspace-hero project-hero">
      <div>
        <h1>我的项目</h1>
        <p>管理多视角照片，跟踪重建任务，查看和下载三维模型。</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="dialogVisible = true">新建项目</el-button>
    </section>

    <section class="project-library" aria-labelledby="library-heading" v-loading="loading">
      <div class="library-head">
        <h2 id="library-heading">项目列表 <span v-if="!loadError">{{ projects.length }}</span></h2>
        <el-input v-model="keyword" placeholder="搜索项目名称" aria-label="搜索项目名称" clearable :prefix-icon="Search" class="search" />
      </div>
      <div v-if="loadError" class="workspace-empty" role="alert">
        <p>项目列表加载失败。{{ loadError }}</p>
        <el-button @click="load">重新加载</el-button>
      </div>
      <div v-else-if="!loading && !filtered.length" class="workspace-empty">
        <strong>{{ keyword.trim() ? '未找到匹配项目' : '还没有重建项目' }}</strong>
        <p>{{ keyword.trim() ? '试试其他项目名称。' : '新建项目后上传同一物体或场景的多视角照片。' }}</p>
        <el-button v-if="keyword.trim()" @click="keyword = ''">清除搜索</el-button>
      </div>
      <div v-else class="project-grid">
        <article v-for="item in filtered" :key="item.id" class="project-card">
          <div class="project-card-head">
            <span class="project-icon"><el-icon :size="21"><FolderOpened /></el-icon></span>
            <span class="project-state">{{ item.model_count ? '已有模型' : item.job_count ? '已有任务' : item.image_count ? '图片已上传' : '待上传照片' }}</span>
          </div>
          <h3><router-link :to="{ name: 'project-detail', params: { id: item.id } }">{{ item.name }}</router-link></h3>
          <p v-if="item.description" class="description" :title="item.description">{{ item.description }}</p>
          <dl class="metrics">
            <div><dt>图片</dt><dd>{{ item.image_count }}<small v-if="item.image_count"> · {{ fmtSize(item.total_image_bytes) }}</small></dd></div>
            <div><dt>任务</dt><dd>{{ item.job_count }}</dd></div>
            <div><dt>模型</dt><dd>{{ item.model_count }}</dd></div>
          </dl>
          <footer class="project-card-foot">
            <span>更新于 {{ fmtTime(item.updated_at || item.created_at) }}</span>
            <el-button text type="danger" size="small" :aria-label="`删除项目 ${item.name}`" @click="onDelete(item)">删除</el-button>
          </footer>
        </article>
      </div>
    </section>

    <el-dialog v-model="dialogVisible" title="新建项目" width="440px">
      <el-form label-width="70px" @submit.prevent="onCreate">
        <el-form-item label="名称">
          <el-input v-model="newName" placeholder="例如：文物数字化" data-testid="new-project-name" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="newDesc" type="textarea" :rows="2" placeholder="项目说明（可选）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" data-testid="create-project-btn" @click="onCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { FolderOpened, Plus, Search } from '@element-plus/icons-vue'
import { projectApi, fmtSize, fmtTime, errMsg, type Project } from '../../api'

const projects = ref<Project[]>([])
const loading = ref(true)
const loadError = ref('')
const keyword = ref('')
const dialogVisible = ref(false)
const creating = ref(false)
const newName = ref('')
const newDesc = ref('')

const filtered = computed(() =>
  projects.value.filter((p) => p.name.toLowerCase().includes(keyword.value.trim().toLowerCase())),
)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    projects.value = await projectApi.list()
  } catch (e) {
    loadError.value = errMsg(e)
  } finally {
    loading.value = false
  }
}

async function onCreate() {
  if (creating.value) return
  if (!newName.value.trim()) {
    ElMessage.warning('请输入项目名称')
    return
  }
  creating.value = true
  try {
    await projectApi.create(newName.value.trim(), newDesc.value)
    ElMessage.success('项目已创建')
    dialogVisible.value = false
    newName.value = ''
    newDesc.value = ''
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    creating.value = false
  }
}

async function onDelete(p: Project) {
  try {
    await ElMessageBox.confirm(`确定删除项目「${p.name}」？项目的图片、任务与模型记录将一并删除。`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    await projectApi.remove(p.id)
    ElMessage.success('已删除')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

onMounted(load)
</script>

<style scoped>
.project-hero { display: flex; justify-content: space-between; align-items: flex-end; gap: 20px; padding: clamp(24px, 5vw, 48px); }
.project-hero :deep(.el-button) { flex: none; --el-button-bg-color: #dbf3e6; --el-button-text-color: #143b2d; --el-button-border-color: #dbf3e6; }
.project-library { margin-top: 30px; min-height: 150px; }
.library-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.library-head h2 { margin: 0; font-size: 21px; }
.library-head h2 span { margin-left: 4px; font-size: 14px; color: var(--workspace-muted); font-weight: 500; }
.search { width: min(240px, 50%); }
.project-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 285px), 1fr)); gap: 15px; }
.project-card { display: flex; flex-direction: column; min-width: 0; padding: 20px; border: 1px solid var(--workspace-line); border-radius: 15px; background: #fff; }
.project-card:hover { border-color: #8ab4a1; }
.project-card-head, .project-card-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.project-icon { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 10px; background: #e7f2eb; color: var(--workspace-accent); }
.project-state { font-size: 12px; color: var(--workspace-muted); }
.project-card h3 { margin: 14px 0 0; font-size: 19px; overflow-wrap: anywhere; }
.project-card h3 a { color: var(--workspace-ink); text-decoration: none; }
.project-card h3 a:hover { text-decoration: underline; }
.description { margin: 7px 0 0; color: var(--workspace-muted); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.metrics { display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 8px; padding: 14px 0; margin: auto 0 0; }
.metrics dt, .project-card-foot { font-size: 12px; color: var(--workspace-muted); }
.metrics dd { margin: 3px 0 0; font-size: 17px; font-weight: 650; }
.metrics small { font-size: 11px; color: var(--workspace-muted); font-weight: 400; }
.project-card-foot { padding-top: 8px; border-top: 1px solid var(--workspace-line); }
.workspace-empty p { margin-top: 8px; color: var(--workspace-muted); }
@media (max-width: 560px) { .project-hero { flex-direction: column; align-items: flex-start; } }
</style>
