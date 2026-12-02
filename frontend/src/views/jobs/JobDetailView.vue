<template>
  <div v-if="job">
    <router-link class="back-link" :to="{ name: 'project-detail', params: { id: job.project_id } }">← 返回项目</router-link>
    <section class="job-heading">
      <div>
        <h1 class="workspace-heading">{{ title }} #{{ job.id }}</h1>
        <p v-if="job.experiment_name">{{ job.experiment_name }}</p>
      </div>
      <el-tag :type="statusType(job.status)" data-testid="job-status">{{ isArchive && job.status === 'SUCCEEDED' ? '已归档' : STATUS_LABELS[job.status] || job.status }}</el-tag>
      <div class="spacer" />
      <el-button
        v-if="!isArchive && ['CREATED', 'QUEUED', 'RUNNING', 'VALIDATING', 'RESUMING'].includes(job.status)"
        type="danger" plain :loading="actionPending === 'cancel'" :disabled="!!actionPending" @click="onCancel"
      >取消任务</el-button>
      <el-button
        v-if="!isArchive && !isLocalReconstruct && !isGeneralLocal && ['FAILED', 'CANCELLED'].includes(job.status)"
        type="warning" plain :loading="actionPending === 'resume'" :disabled="!!actionPending" @click="onResume"
      >{{ isRegionJob ? '重新入队' : '断点恢复' }}</el-button>
    </section>

    <el-alert v-if="jobError" type="warning" :closable="false" show-icon class="sync-error">
      <template #title>任务状态暂未更新。{{ jobError }}</template>
      <el-button text @click="refreshJob">立即重试</el-button>
    </el-alert>

    <el-row :gutter="16">
      <el-col :xs="24" :md="15">
        <el-card shadow="never" class="section">
          <template #header><span>{{ sectionTitle }}</span></template>
          <div v-if="!isArchive" class="job-progress-meta">
            <div><strong>{{ stageHeadline }}</strong><span v-if="elapsed" class="elapsed">耗时 {{ elapsed }}</span></div>
            <span v-if="!isSettled()" class="live" role="status">{{ jobError ? '等待重新连接' : '自动更新中' }}</span>
          </div>
          <el-progress
            v-if="!isArchive"
            :percentage="Math.round(job.progress)"
            :stroke-width="10"
            :status="job.status === 'FAILED' ? 'exception' : job.status === 'SUCCEEDED' ? 'success' : undefined"
            style="margin-bottom: 20px"
          />
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item v-if="!isArchive" label="当前阶段">{{ job.current_stage ? stageLabel(job.current_stage) : '-' }}</el-descriptions-item>
            <el-descriptions-item v-if="job.experiment_name" label="版本名称">{{ job.experiment_name }}</el-descriptions-item>
            <el-descriptions-item label="任务模式">{{ modeLabel }}</el-descriptions-item>
            <el-descriptions-item v-if="!isRegionJob" label="引擎版本">{{ job.engine_version || (isArchive ? '未知（未留存）' : '-') }}</el-descriptions-item>
            <el-descriptions-item :label="isArchive ? '原始运行开始' : '开始时间'">{{ runTime(job.started_at) }}</el-descriptions-item>
            <el-descriptions-item :label="isArchive ? '原始运行结束' : '结束时间'">{{ runTime(job.finished_at) }}</el-descriptions-item>
            <template v-if="!isRegionJob && !isArchive && !isLocalReconstruct">
              <el-descriptions-item label="GPU">{{ job.config?.use_gpu ? '启用' : '未启用' }}</el-descriptions-item>
              <el-descriptions-item label="质量预设">{{ job.config?.preset ? (PRESET_LABELS[job.config.preset] || job.config.preset) : '—' }}</el-descriptions-item>
              <el-descriptions-item label="匹配策略">{{ job.config?.matcher ? (MATCHER_LABELS[job.config.matcher] || job.config.matcher) : '—' }}</el-descriptions-item>
              <el-descriptions-item label="稠密/网格">{{ job.config?.enable_dense ? '开' : '关' }} / {{ job.config?.enable_mesh ? '开' : '关' }}</el-descriptions-item>
            </template>
          </el-descriptions>
          <el-alert
            v-if="job.status === 'FAILED'"
            type="error" :closable="false" style="margin-top: 12px"
            :title="isRegionJob ? '区域提取失败' : `失败阶段：${job.error_stage ? stageLabel(job.error_stage) : '-'}`"
            :description="`${job.error_code || ''}: ${job.error_message || ''}`"
            show-icon
          />
          <el-alert
            v-if="job.status === 'SUCCEEDED'"
            type="success" :closable="false" style="margin-top: 12px"
            :title="isArchive ? '实验产物已归档，仅供对照，不代表重新运行' : isRegionJob ? '区域提取完成，已导出独立模型' : isLocalReconstruct || isGeneralLocal ? '局部更新完成，已生成独立点云候选' : isMeshPatch ? '网格补丁已发布' : isMock ? '模拟重建完成，已生成测试模型' : '重建完成，模型已发布'"
            show-icon
          />
          <div v-if="job.status === 'SUCCEEDED'" class="results">
            <router-link v-if="primaryResult" class="result-primary" :to="{ name: 'model-viewer', params: { id: primaryResult.id } }">查看模型 #{{ primaryResult.id }} →</router-link>
            <router-link class="result-link" :to="{ name: 'project-detail', params: { id: job.project_id }, hash: '#project-models' }">前往项目查看与下载结果</router-link>
            <span v-if="resultError" role="alert">模型列表加载失败。 <button class="link-button" @click="loadResults(job)">重试</button></span>
          </div>
          <el-alert
            v-if="textureFallback"
            type="warning" :closable="false" style="margin-top: 12px"
            title="未生成照片贴图" :description="textureFallback" show-icon
          />
        </el-card>

        <el-card v-if="!isRegionJob || allStages.length" shadow="never" class="section">
          <template #header><span>{{ isArchive ? '已留存的阶段证据' : '阶段时间线' }}</span></template>
          <el-empty v-if="isArchive && !allStages.length" description="未留存可归属到本实验的阶段记录" :image-size="64" />
          <el-steps v-else data-testid="job-stage-timeline" direction="vertical" style="max-height: 480px; overflow: auto">
            <el-step
              v-for="st in allStages"
              :key="st.stage"
              :title="stageLabel(st.stage)"
              :description="st.description"
              :status="st.stepStatus"
            />
          </el-steps>
        </el-card>

        <el-card v-if="frozenConfig" shadow="never" class="section">
          <template #header><span>冻结配置（任务创建时确定，恢复不改变）</span></template>
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item v-for="(value, key) in frozenResolved" :key="key" :label="resolvedLabel(String(key))">{{ value }}</el-descriptions-item>
          </el-descriptions>
          <p v-if="job.config?.matcher_decision" class="ver-desc">{{ job.config.matcher_decision }}</p>
          <template v-if="frozenPreflight">
            <el-divider />
            <span class="label">提交预检</span>
            <el-descriptions :column="3" border size="small" style="margin-top: 8px">
              <el-descriptions-item label="图片数">{{ frozenPreflight.image_count }}</el-descriptions-item>
              <el-descriptions-item label="总字节数">{{ fmtSize(Number(frozenPreflight.total_bytes || 0)) }}</el-descriptions-item>
              <el-descriptions-item label="视角重叠">{{ frozenPreflight.view_overlap === 'unknown_until_registration' ? '注册后判定' : frozenPreflight.view_overlap }}</el-descriptions-item>
              <el-descriptions-item v-for="(count, status) in frozenPreflight.quality_summary || {}" :key="status" :label="`质量 ${status}`">{{ count }}</el-descriptions-item>
            </el-descriptions>
            <el-alert
              v-for="(warning, index) in frozenPreflight.warnings || []" :key="index"
              type="warning" :closable="false" style="margin-top: 8px" :title="String(warning)" show-icon
            />
          </template>
          <template v-if="frozenCapability">
            <el-divider />
            <span class="label">GPU 能力核查</span>
            <el-descriptions :column="3" border size="small" style="margin-top: 8px">
              <el-descriptions-item label="CUDA COLMAP">{{ frozenCapability.colmap_has_cuda ? '可用' : '不可用' }}</el-descriptions-item>
              <el-descriptions-item label="请求 GPU">{{ (frozenCapability.requested_gpu_index || []).join(', ') || '-' }}</el-descriptions-item>
              <el-descriptions-item label="可见 GPU">{{ frozenCapability.visible_gpu_count ?? '未知（无法探测）' }}</el-descriptions-item>
            </el-descriptions>
          </template>
        </el-card>
      </el-col>

      <el-col :xs="24" :md="9">
        <el-card shadow="never" class="section">
          <template #header>
            <div class="card-head">
              <span>{{ isArchive ? '已留存的日志' : '任务日志' }}</span>
              <el-select v-if="logStages.length && !isRegionJob" v-model="logStage" size="small" clearable aria-label="日志阶段" placeholder="全部阶段" style="width: 150px" @change="loadLogs">
                <el-option v-for="stage in logStages" :key="stage" :label="stageLabel(stage)" :value="stage" />
              </el-select>
            </div>
          </template>
          <div v-if="logError" class="log-error" role="alert">日志暂不可用。 <button class="link-button" @click="loadLogs">重试</button></div>
          <pre class="logs" data-testid="job-logs">{{ logs || (isArchive ? '未留存此项日志；可查看已记录阶段。' : '暂无日志') }}</pre>
        </el-card>
      </el-col>
    </el-row>
  </div>
  <div v-else class="workspace-empty" :role="jobError ? 'alert' : 'status'">
    <p>{{ jobError ? `无法加载任务：${jobError}` : '正在加载任务…' }}</p>
    <el-button v-if="jobError" @click="refreshJob">重新加载</el-button>
    <router-link class="back-link" :to="{ name: 'projects' }">← 我的项目</router-link>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { jobApi, modelApi, fmtTime, fmtSize, errMsg, parseApiTime, STAGE_LABELS, STATUS_LABELS, type Job, type JobEvent, type ModelItem } from '../../api'

const props = defineProps<{ id: string }>()
const job = ref<Job | null>(null)
const logs = ref('')
const logStage = ref<string | null>(null)
const jobError = ref('')
const logError = ref(false)
const resultError = ref(false)
const results = ref<ModelItem[]>([])
const primaryResult = computed(() => results.value.find((model) => model.format === 'glb') ?? results.value.find((model) => model.format === 'ply'))
const syncedAt = ref(Date.now())
const actionPending = ref<'cancel' | 'resume' | ''>('')
const lifecycle = new AbortController()
let jobRequest: AbortController | undefined
let logRequest: AbortController | undefined
let timer: number | undefined
const PRESET_LABELS: Record<string, string> = { fast: '快速', standard: '标准', high: '高精度', speed: '提速', speed_preview: '快速预览' }
const MATCHER_LABELS: Record<string, string> = { auto: '自动', exhaustive: '穷举', sequential: '顺序' }
const isMock = computed(() => job.value?.pipeline_mode === 'mock')
const isRegionJob = computed(() => job.value?.pipeline_mode === 'local_update')
const isLocalReconstruct = computed(() => job.value?.pipeline_mode === 'local_reconstruct')
const isGeneralLocal = computed(() => job.value?.pipeline_mode === 'local_general')
const isMeshPatch = computed(() => job.value?.pipeline_mode === 'local_mesh')

const frozenConfig = computed(() => {
  const config = job.value?.config
  return config && !isArchive.value && !isRegionJob.value ? config : null
})
const frozenResolved = computed<Record<string, unknown>>(() => (job.value?.config?.resolved as Record<string, unknown>) || {})
const frozenPreflight = computed(() => (job.value?.config?.preflight || null) as { image_count?: number; total_bytes?: number; view_overlap?: string; quality_summary?: Record<string, number>; warnings?: string[] } | null)
const frozenCapability = computed(() => (job.value?.config?.capability || null) as { colmap_has_cuda?: boolean; requested_gpu_index?: number[]; visible_gpu_count?: number | null } | null)
const RESOLVED_LABELS: Record<string, string> = {
  max_features: 'SIFT 特征上限', matcher: '匹配策略', poisson_depth: 'Poisson 深度', poisson_threads: 'Poisson 线程',
  poisson_trim: 'Poisson trim', dense_max_image_size: '稠密最大边长', patchmatch_iterations: 'PatchMatch 迭代', patchmatch_geometric_iterations: '几何 PatchMatch 迭代',
  fusion_threads: '融合线程', texture_start_scale: '贴图起始档', gpu_index: 'GPU 索引',
}
function resolvedLabel(key: string) {
  return RESOLVED_LABELS[key] || key
}
const isArchive = computed(() => job.value?.pipeline_mode === 'experiment')
const title = computed(() => isArchive.value ? '实验归档' : isRegionJob.value ? '区域提取任务' :
  isLocalReconstruct.value ? '新增照片局部重建任务' : isGeneralLocal.value ? '通用局部更新任务' :
  isMeshPatch.value ? '局部网格补丁任务' : '重建任务')
const sectionTitle = computed(() => isArchive.value ? '离线实验留存记录' : isRegionJob.value ? '区域提取（非局部重建）' :
  isLocalReconstruct.value ? '新增照片局部重建（仅生成点云候选）' :
  isGeneralLocal.value ? '通用局部更新（注册 + 局部融合点云候选）' :
  isMeshPatch.value ? '局部网格补丁（父侧几何/贴图原样保留，失败即拒绝发布）' : '执行状态（进度为阶段权重估算值）')
const modeLabel = computed(() => isArchive.value ? '实验归档（只读）' : isRegionJob.value ? '区域提取：从已有网格裁剪导出' :
  isLocalReconstruct.value ? '新增照片局部重建（点云候选）' :
  isGeneralLocal.value ? '通用局部更新：任意新增照片注册到父模型（点云候选）' :
  isMeshPatch.value ? '局部网格补丁：源点云候选网格化并与父网格缝合' : job.value?.pipeline_mode === 'mock' ? '模拟管线' : 'COLMAP 真实重建')

const stageHeadline = computed(() => {
  const current = job.value
  if (!current) return ''
  if (current.status === 'SUCCEEDED') return '模型已发布'
  if (current.status === 'FAILED') return '执行失败'
  if (current.status === 'CANCELLED') return '任务已取消'
  if (current.current_stage) return stageLabel(current.current_stage)
  return current.status === 'QUEUED' ? '等待执行进程领取' : '等待阶段记录'
})

function runTime(value: string | null) {
  if (!isArchive.value) return fmtTime(value)
  // The archive preserves the database's naive UTC values, not local wall clock time.
  return value ? `${value.replace('T', ' ')} UTC` : '未知（未留存）'
}

function stageLabel(stage: string) {
  return STAGE_LABELS[stage] || stage
}

const elapsed = computed(() => {
  const started = job.value?.started_at
  if (!started) return ''
  const finished = job.value?.finished_at
  const seconds = Math.max(0, Math.floor(((finished ? parseApiTime(finished).getTime() : syncedAt.value) - parseApiTime(started).getTime()) / 1000))
  if (!Number.isFinite(seconds)) return ''
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  return hours ? `${hours} 小时 ${minutes} 分` : minutes ? `${minutes} 分 ${seconds % 60} 秒` : `${seconds} 秒`
})

const LOCAL_GENERAL_ORDER = ['IMAGE_VALIDATION', 'REGISTER_NEW_VIEWS', 'IMAGE_UNDISTORTION',
  'DENSE_RECONSTRUCTION', 'STEREO_FUSION', 'EXPORTING']

const MESH_PATCH_ORDER = ['IMAGE_VALIDATION', 'LOCAL_MESH_CUT', 'LOCAL_MESHING', 'LOCAL_STITCH', 'VALIDATION', 'EXPORTING']

const STAGE_ORDER = [
  'IMAGE_VALIDATION', 'FEATURE_EXTRACTION', 'FEATURE_MATCHING', 'SPARSE_RECONSTRUCTION',
  'IMAGE_UNDISTORTION', 'DENSE_RECONSTRUCTION', 'STEREO_FUSION', 'MESHING', 'TEXTURING', 'EXPORTING',
]

const textureFallback = computed(() => {
  const events = job.value?.events?.filter((event) => event.stage === 'TEXTURING') || []
  const outcome = [...events].reverse().find((event) =>
    event.status !== 'running' && !(event.status === 'skipped' && event.message?.includes('检查点有效')),
  )
  if (!outcome || !['skipped', 'warning'].includes(outcome.status)) return ''
  return outcome.message || '任务未生成照片贴图，请查看可用的导出模型。'
})

const allStages = computed(() => {
  const events: JobEvent[] = job.value?.events || []
  const byStage: Record<string, JobEvent[]> = {}
  for (const e of events) (byStage[e.stage] ||= []).push(e)
  const current = job.value?.current_stage
  const order = isRegionJob.value ? ['LOCAL_UPDATE'] : isGeneralLocal.value ? LOCAL_GENERAL_ORDER :
    isMeshPatch.value ? MESH_PATCH_ORDER : STAGE_ORDER
  const observed = [...new Set([...order, ...events.map((event) => event.stage), ...(current ? [current] : [])])]
  return observed.filter((s) => byStage[s]?.length || s === current).map((s) => {
    const evs = byStage[s] || []
    const latest = evs[evs.length - 1]
    const durations = evs.filter((e) => e.duration_ms != null).map((e) => e.duration_ms!)
    const dur = durations.length ? durations.reduce((a, b) => a + b, 0) : null
    let description = latest?.message || ''
    if (latest?.status === 'warning') description = description ? `有警告 · ${description}` : '有警告'
    if (latest?.status === 'skipped' && !description) description = '已跳过'
    if (isArchive.value && latest?.started_at && latest.finished_at) {
      description += `\n${runTime(latest.started_at)} → ${runTime(latest.finished_at)}`
    }
    if (dur != null) description += `（${(dur / 1000).toFixed(1)}s）`
    else if (isArchive.value) description += '（耗时未知）'
    let stepStatus: 'wait' | 'process' | 'finish' | 'error' = 'wait'
    if (latest?.status === 'completed') stepStatus = 'finish'
    else if (latest?.status === 'failed') stepStatus = 'error'
    else if (latest?.status === 'cancelled') stepStatus = 'error'
    else if (latest?.status === 'running') stepStatus = 'process'
    else if (latest?.status === 'skipped' || latest?.status === 'warning') stepStatus = 'finish'
    else if (job.value?.current_stage === s) stepStatus = 'process'
    return { stage: s, description: description || ' ', stepStatus }
  })
})

const logStages = computed(() => allStages.value.map(({ stage }) => stage))

function isSettled() {
  return !!job.value && (isArchive.value || ['SUCCEEDED', 'FAILED', 'CANCELLED'].includes(job.value.status))
}

function statusType(s: string) {
  if (s === 'SUCCEEDED') return 'success'
  if (s === 'FAILED') return 'danger'
  if (s === 'CANCELLED' || s === 'CANCEL_REQUESTED') return 'info'
  return 'warning'
}

async function loadResults(current: Job) {
  resultError.value = false
  try {
    const items = await modelApi.list(current.project_id)
    if (!lifecycle.signal.aborted) results.value = items.filter((model) => model.job_id === current.id)
  } catch {
    if (!lifecycle.signal.aborted) resultError.value = true
  }
}

async function loadLogs() {
  logRequest?.abort()
  const request = new AbortController()
  logRequest = request
  logError.value = false
  try {
    const value = await jobApi.logs(Number(props.id), logStage.value || undefined, request.signal)
    if (!request.signal.aborted) logs.value = value
  } catch {
    if (!request.signal.aborted) logError.value = true
  } finally {
    if (logRequest === request) logRequest = undefined
  }
}

async function refreshJob() {
  window.clearTimeout(timer)
  jobRequest?.abort()
  if (lifecycle.signal.aborted) return
  const request = new AbortController()
  jobRequest = request
  let retry = true
  try {
    const current = await jobApi.get(Number(props.id), request.signal)
    if (request.signal.aborted) return
    job.value = current
    syncedAt.value = Date.now()
    jobError.value = ''
    if (!logRequest || isSettled()) void loadLogs()
    if (current.status === 'SUCCEEDED') void loadResults(current)
  } catch (e) {
    if (request.signal.aborted) return
    jobError.value = errMsg(e)
    retry = ![401, 403, 404].includes((e as { response?: { status?: number } }).response?.status ?? 0)
  } finally {
    if (jobRequest === request) jobRequest = undefined
    if (!request.signal.aborted && retry && !isSettled()) {
      timer = window.setTimeout(refreshJob, jobError.value ? 5000 : 2000)
    }
  }
}

async function onCancel() {
  if (actionPending.value) return
  actionPending.value = 'cancel'
  try {
    await jobApi.cancel(Number(props.id))
    ElMessage.success('取消请求已提交')
    await refreshJob()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    actionPending.value = ''
  }
}

async function onResume() {
  if (actionPending.value) return
  actionPending.value = 'resume'
  try {
    await jobApi.resume(Number(props.id))
    if (job.value) job.value = { ...job.value, status: 'RESUMING', current_stage: null, progress: 0 }
    ElMessage.success(isRegionJob.value ? '区域提取任务已重新入队' : '任务已重新入队，将从有效检查点恢复')
    await refreshJob()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    actionPending.value = ''
  }
}

onMounted(refreshJob)
onBeforeUnmount(() => {
  lifecycle.abort()
  jobRequest?.abort()
  logRequest?.abort()
  window.clearTimeout(timer)
})
</script>

<style scoped>
.back-link { display: inline-block; margin: 0 0 12px; font-size: 14px; }
.workspace-empty .back-link { margin: 0 12px; }
.job-heading { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
.job-heading p { margin: 6px 0 0; color: var(--workspace-muted); }
.job-heading .el-button { margin: 0; }
.spacer { flex: 1; }
.section { margin-bottom: 16px; }
.sync-error { margin-bottom: 14px; }
.card-head, .job-progress-meta { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
.job-progress-meta { margin-bottom: 10px; }
.elapsed { margin-left: 10px; }
.live, .elapsed { color: var(--workspace-muted); font-size: 13px; }
.live::before { content: ""; display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #478269; margin-right: 6px; }
.results { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-top: 12px; font-size: 14px; }
.result-primary { padding: 8px 12px; border-radius: 7px; background: var(--workspace-accent); color: #fff; text-decoration: none; }
.link-button { background: none; padding: 0; border: 0; color: var(--workspace-accent); text-decoration: underline; cursor: pointer; }
.log-error { margin-bottom: 10px; font-size: 13px; color: #8d391e; }
@media (max-width: 550px) {
  .section :deep(.el-descriptions__table) { table-layout: fixed; overflow-wrap: anywhere; }
  .section :deep(.el-descriptions__cell) { padding: 5px; }
}
.logs {
  background: #172c26;
  color: #d3eadb;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
  padding: 12px;
  border-radius: 6px;
  max-height: 560px;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  margin: 0;
}
</style>
