<template>
  <div v-if="project" class="project-detail">
    <router-link class="back-link" :to="{ name: 'projects' }">← 我的项目</router-link>
    <section class="workspace-hero detail-hero">
      <div>
        <h1>{{ project.name }}</h1>
        <p v-if="project.description">{{ project.description }}</p>
      </div>
      <dl class="project-metrics">
        <div><dt>图片</dt><dd>{{ project.image_count }}</dd></div>
        <div><dt>任务</dt><dd>{{ project.job_count }}</dd></div>
        <div><dt>模型</dt><dd>{{ project.model_count }}</dd></div>
      </dl>
    </section>

    <el-alert v-if="loadError || sectionsError" type="error" :closable="false" show-icon class="load-alert">
      <template #title>{{ loadError || sectionsError }}</template>
      <el-button text @click="loadAll">重新加载</el-button>
    </el-alert>

    <section class="next-action" aria-label="下一步">
      <div>
        <h2>{{ nextAction.title }}</h2>
        <p>{{ nextAction.hint }}</p>
      </div>
      <div class="next-buttons">
        <router-link v-if="activeJob" :to="{ name: 'job-detail', params: { id: activeJob.id } }">查看任务 #{{ activeJob.id }}</router-link>
        <a v-else-if="models.length" href="#project-models">查看已有模型</a>
        <el-button v-if="!activeJob && (project.image_count >= 3 || models.length)" type="primary" :icon="VideoPlay" :disabled="!canSubmitJob" @click="jobDialogVisible = true">创建重建任务</el-button>
        <el-button v-else-if="!activeJob" type="primary" :icon="Upload" :disabled="uploading || qcLoading" @click="filePicker?.click()">上传照片</el-button>
      </div>
    </section>

    <nav class="project-nav" aria-label="项目内容">
      <a href="#project-photos">照片与质量</a><a href="#project-jobs">重建任务</a><a href="#project-models">模型成果</a>
      <el-button text size="small" :loading="loading" :disabled="uploading || qcLoading" @click="loadAll">刷新项目</el-button>
    </nav>

    <!-- 上传区 -->
    <el-card id="project-photos" shadow="never" class="section">
      <template #header>
        <div class="card-head">
          <div><h2>照片与质量</h2><p>{{ fmtSize(project.total_image_bytes) }} · {{ qualityText }}</p></div>
          <div class="card-actions">
          <el-button :loading="qcLoading" :disabled="uploading || !project.image_count" @click="onQualityCheck">质量检查</el-button>
          <input ref="filePicker" type="file" hidden multiple accept=".jpg,.jpeg,.png,.tif,.tiff,.bmp,.webp" @change="onFilePick" />
          <el-button type="primary" plain :icon="Upload" :disabled="uploading || qcLoading" @click="filePicker?.click()">上传图片</el-button>
          </div>
        </div>
      </template>
      <el-alert v-if="qualityError" :title="qualityError" type="warning" :closable="false" show-icon class="load-alert" />
      <div v-if="uploadSummary" class="upload-summary" data-testid="upload-summary">
        <el-progress :percentage="uploadPct" aria-label="图片上传总进度" />
        <span role="status">{{ uploadSummary }}</span>
      </div>
      <ul v-if="uploadFailures.length" class="upload-failures" aria-label="上传失败的图片">
        <li v-for="item in uploadFailures" :key="item.id">
          <span><strong>{{ item.file.name }}</strong>：{{ item.reason }}</span>
          <el-button size="small" :disabled="uploading" :aria-label="`重试 ${item.file.name}`" @click="uploadFiles([item])">重试</el-button>
          <el-button size="small" text :disabled="uploading" :aria-label="`移除 ${item.file.name}`" @click="removeUploadFailure(item.id)">移除</el-button>
        </li>
      </ul>
      <div v-if="project.images.length === 0" class="empty">上传同一物体或场景的多视角照片。至少需要 3 张，拍摄时保留相邻照片的视野重叠，补充较高角度的照片以覆盖顶部。</div>
      <div class="thumb-grid">
        <div v-for="img in project.images" :key="img.id" class="thumb-item">
          <div class="thumb-box">
            <img v-if="thumbs[img.id]" :src="thumbs[img.id]" :alt="img.original_filename" loading="lazy" @error="markThumbnailFailed(img.id)" />
            <div v-else-if="img.has_thumbnail && !failedThumbs.has(img.id)" class="thumb-loading" role="status" aria-label="正在加载缩略图"><el-icon class="is-loading"><Loading /></el-icon></div>
            <button v-else-if="img.has_thumbnail" class="thumb-retry" @click="retryThumbnail(img.id)">重试缩略图</button>
            <span v-else class="thumb-placeholder">无缩略图</span>
            <el-tag v-if="img.quality_status === 'ok'" class="qtag" type="success" size="small">通过</el-tag>
            <el-tag v-else-if="img.quality_status === 'warning'" class="qtag" type="warning" size="small">警告</el-tag>
            <el-tag v-else-if="img.quality_status === 'invalid'" class="qtag" type="danger" size="small">无效</el-tag>
            <el-tag v-else class="qtag" type="info" size="small">待检</el-tag>
          </div>
          <div class="thumb-name" :title="img.original_filename">{{ img.original_filename }}</div>
          <div class="thumb-meta">{{ img.width }}×{{ img.height }} · {{ fmtSize(img.file_size) }}</div>
          <p v-if="img.quality_status === 'warning' || img.quality_status === 'invalid'" class="thumb-note">
            {{ qualityNotes[img.id] || (notesError ? '原因暂不可用，请刷新项目' : '未记录具体原因') }}
          </p>
          <el-button size="small" type="danger" text :disabled="uploading || qcLoading || deletingImage !== null" @click="onDeleteImage(img)">删除</el-button>
        </div>
      </div>
    </el-card>

    <!-- 任务列表 -->
    <el-card id="project-jobs" shadow="never" class="section">
      <template #header><div class="card-head"><h2>重建任务</h2></div></template>
      <el-table :data="jobs" :empty-text="jobsError ? '任务列表暂不可用' : loading ? '正在加载…' : '还没有任务'" size="small" @row-click="(row: Job) => $router.push({ name: 'job-detail', params: { id: row.id } })">
        <el-table-column label="任务 ID" width="80"><template #default="{ row }">#{{ row.id }}</template></el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ STATUS_LABELS[row.status] || row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="当前阶段" width="140">
          <template #default="{ row }">{{ row.current_stage ? STAGE_LABELS[row.current_stage] || row.current_stage : '-' }}</template>
        </el-table-column>
        <el-table-column label="进度" width="180">
          <template #default="{ row }"><el-progress :percentage="Math.round(row.progress)" :status="row.status === 'FAILED' ? 'exception' : row.status === 'SUCCEEDED' ? 'success' : undefined" /></template>
        </el-table-column>
        <el-table-column label="模式" min-width="180"><template #default="{ row }">{{ PIPELINE_LABELS[row.pipeline_mode] || row.pipeline_mode }}</template></el-table-column>
        <el-table-column label="创建时间" width="170"><template #default="{ row }">{{ fmtTime(row.created_at) }}</template></el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button size="small" text type="primary" @click.stop="$router.push({ name: 'job-detail', params: { id: row.id } })">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 模型列表 -->
    <el-card id="project-models" shadow="never" class="section">
      <template #header><div class="card-head"><h2>模型成果</h2></div></template>
      <el-table :data="models" :empty-text="modelsError ? '模型列表暂不可用' : loading ? '正在加载…' : '任务发布后，模型将在这里显示'" size="small">
        <el-table-column label="模型 ID" width="80"><template #default="{ row }">#{{ row.id }}</template></el-table-column>
        <el-table-column label="类型" min-width="185">
          <template #default="{ row }">
            {{ modelTypeLabel(row.model_type) }} ({{ row.format.toUpperCase() }})
            <el-tag v-if="row.stage_origin === 'LOCAL_REGION'" type="info" size="small">区域提取结果</el-tag>
            <el-tag v-else-if="row.stage_origin === 'LOCAL_POINT_FUSION'" type="info" size="small">局部重建 · 融合点云</el-tag>
            <el-tag v-else-if="row.stage_origin === 'LOCAL_MESH_PATCH'" type="info" size="small">局部网格补丁</el-tag>
            <el-tag v-else-if="isPhotoTexture(row)" type="success" size="small">照片贴图</el-tag>
            <el-tag v-else-if="row.stage_origin === 'WEB_REEXPORT'" type="info" size="small">修正版</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="来源任务 / 实验" min-width="210" show-overflow-tooltip>
          <template #default="{ row }">
            {{ jobsById.get(row.job_id)?.experiment_name || (row.job_id ? `任务 #${row.job_id}` : '未命名') }}
            <el-tag v-if="jobsById.get(row.job_id)?.pipeline_mode === 'experiment'" size="small" type="warning">实验归档</el-tag>
            <el-tag v-else-if="jobsById.get(row.job_id)?.pipeline_mode === 'mock'" size="small" type="info">模拟</el-tag>
            <small v-if="jobsById.get(row.job_id)?.experiment_name"> · #{{ row.job_id }}</small>
          </template>
        </el-table-column>
        <el-table-column label="大小" width="110"><template #default="{ row }">{{ fmtSize(row.file_size) }}</template></el-table-column>
        <el-table-column label="几何规模" width="145"><template #default="{ row }">{{ geometryLabel(row) }}</template></el-table-column>
        <el-table-column label="三角面" width="105"><template #default="{ row }">{{ row.face_count > 0 ? row.face_count.toLocaleString() : '—' }}</template></el-table-column>
        <el-table-column label="生成时间" width="170"><template #default="{ row }">{{ fmtTime(row.created_at) }}</template></el-table-column>
        <el-table-column label="操作" width="180">
          <template #default="{ row }">
            <el-button v-if="row.model_type === 'web' || row.format === 'glb' || row.format === 'ply'" size="small" type="primary" plain @click="$router.push({ name: 'model-viewer', params: { id: row.id } })">查看</el-button>
            <el-button size="small" :loading="downloadingId === row.id" :disabled="downloadingId !== null" @click="downloadModel(row.id)">下载</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 重建任务配置 -->
    <el-dialog v-model="jobDialogVisible" title="创建重建任务" width="480px">
      <el-form label-width="110px">
        <el-form-item label="版本名称">
          <el-input v-model="jobForm.experiment_name" maxlength="120" placeholder="可选，如 Bridge · 双卡 3000" />
        </el-form-item>
        <el-form-item label="质量预设">
          <el-radio-group v-model="jobForm.preset">
            <el-radio-button value="fast">快速</el-radio-button>
            <el-radio-button value="speed">提速</el-radio-button>
            <el-radio-button value="standard">标准</el-radio-button>
            <el-radio-button value="high">高精度</el-radio-button>
            <el-radio-button value="speed_preview" :disabled="!jobForm.enable_dense">快速预览</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="jobForm.preset === 'speed_preview'">
          <el-alert type="warning" :closable="false" show-icon
            title="光度 3 次、几何 2 次。适合快速看整体，局部表面可能出现缺口。需要经验证的 CUDA COLMAP。" />
        </el-form-item>
        <el-form-item label="匹配策略">
          <el-select v-model="jobForm.matcher" style="width: 100%">
            <el-option label="自动选择" value="auto" />
            <el-option label="穷举匹配（无序照片）" value="exhaustive" />
            <el-option label="顺序匹配（视频帧/连续拍摄）" value="sequential" />
          </el-select>
        </el-form-item>
        <el-form-item label="稠密重建">
          <el-switch v-model="jobForm.enable_dense" :disabled="jobForm.preset === 'speed_preview'" />
          <span class="hint">生成稠密点云（GPU 推荐，耗时较长）</span>
        </el-form-item>
        <el-form-item label="网格生成">
          <el-switch v-model="jobForm.enable_mesh" :disabled="!jobForm.enable_dense" />
          <span class="hint">{{ jobForm.enable_dense ? '从稠密点云生成表面网格与 GLB' : '启用稠密重建后可生成网格' }}</span>
        </el-form-item>
      </el-form>
      <el-alert v-if="submitError" :title="submitError" type="error" :closable="false" show-icon />
      <template #footer>
        <el-button @click="jobDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" :disabled="!canSubmitJob" data-testid="submit-job-btn" @click="onSubmitJob">提交任务</el-button>
      </template>
    </el-dialog>
  </div>
  <div v-else class="workspace-empty" :role="loadError ? 'alert' : 'status'">
    <p>{{ loadError || '正在加载项目…' }}</p>
    <el-button v-if="loadError" @click="loadAll">重新加载</el-button>
    <router-link class="back-link" :to="{ name: 'projects' }">← 我的项目</router-link>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Loading, Upload, VideoPlay } from '@element-plus/icons-vue'
import {
  imageApi, jobApi, modelApi, projectApi,
  fmtSize, fmtTime, errMsg,
  ACTIVE_JOB_STATUSES, PIPELINE_LABELS, STAGE_LABELS, STATUS_LABELS, isPhotoTexture,
  type ImageBrief, type Job, type ModelItem, type ProjectDetail,
} from '../../api'

const props = defineProps<{ id: string }>()
const router = useRouter()
const route = useRoute()
const lifetime = new AbortController()
const project = ref<ProjectDetail | null>(null)
const jobs = ref<Job[]>([])
const models = ref<ModelItem[]>([])
const loading = ref(true)
const loadError = ref('')
const jobsError = ref(false)
const modelsError = ref(false)
const sectionsError = computed(() => {
  const sections = [jobsError.value && '任务列表', modelsError.value && '模型成果'].filter(Boolean)
  return sections.length ? `${sections.join('、')}加载失败，请刷新重试。` : ''
})
const thumbs = ref<Record<number, string>>({})
const failedThumbs = reactive(new Set<number>())
const pendingThumbs = new Set<number>()
const qualityNotes = ref<Record<number, string | null>>({})
const notesError = ref(false)
const qualityError = ref('')
const downloadingId = ref<number | null>(null)
const deletingImage = ref<number | null>(null)
const qcLoading = ref(false)
const uploading = ref(false)
const uploadPct = ref(0)
const uploadSummary = ref('')
const filePicker = ref<HTMLInputElement | null>(null)
interface UploadEntry { id: number; file: File }
const uploadFailures = ref<(UploadEntry & { reason: string })[]>([])
const MAX_BATCH_FILES = 12
const MAX_BATCH_BYTES = 64 * 1024 * 1024
let uploadRequest: AbortController | undefined
let nextUploadId = 0
const jobDialogVisible = ref(false)
const submitting = ref(false)
const submitError = ref('')
const jobsById = computed(() => new Map(jobs.value.map((job) => [job.id, job])))
const jobForm = ref({ experiment_name: '', preset: 'standard', matcher: 'auto', enable_dense: true, enable_mesh: true })

const activeJob = computed(() => jobs.value.find((job) => ACTIVE_JOB_STATUSES.has(job.status)))
const pendingPhotos = computed(() => project.value?.quality_summary?.pending ?? 0)
const invalidPhotos = computed(() => project.value?.quality_summary?.invalid ?? 0)
const canSubmitJob = computed(() => !loading.value && !loadError.value && !jobsError.value && !uploading.value &&
  !qcLoading.value && !activeJob.value && !pendingPhotos.value && !invalidPhotos.value && (project.value?.image_count ?? 0) >= 3)
const nextAction = computed(() => {
  if (activeJob.value) return { title: '重建任务进行中', hint: '在任务详情中查看排队状态、进度和日志。' }
  if ((project.value?.image_count ?? 0) < 3) return { title: '上传多视角照片', hint: '至少准备 3 张同一场景的照片。上传完成后自动检查质量。' }
  if (pendingPhotos.value) return { title: '完成照片质量检查', hint: '待检查的照片可在「照片与质量」中手动检查。' }
  if (invalidPhotos.value) return { title: '先处理无效照片', hint: '查看照片下方的原因，移除无效照片并补充有效视角。' }
  return { title: '可以创建重建任务', hint: '选择参数后提交，系统会打开任务详情并自动跟踪进度。' }
})
const qualityText = computed(() => {
  const q = project.value?.quality_summary || {}
  return `通过 ${q.ok || 0} · 警告 ${q.warning || 0} · 无效 ${q.invalid || 0} · 待检 ${q.pending || 0}`
})

watch(() => jobForm.value.enable_dense, (enabled) => {
  if (!enabled) jobForm.value.enable_mesh = false
})
watch(jobDialogVisible, (visible) => {
  if (visible) submitError.value = ''
})

function statusType(s: string) {
  if (s === 'SUCCEEDED') return 'success'
  if (s === 'FAILED') return 'danger'
  if (s === 'CANCELLED' || s === 'CANCEL_REQUESTED') return 'info'
  return 'warning'
}
function modelTypeLabel(t: string) {
  return { sparse_pointcloud: '稀疏点云', dense_pointcloud: '稠密点云', mesh: '网格', web: 'Web 展示' }[t] || t
}

function geometryLabel(model: ModelItem) {
  if (model.face_count > 0 || model.model_type === 'mesh' || model.model_type === 'web') {
    return `${(model.vertex_count || 0).toLocaleString()} 顶点`
  }
  return `${(model.point_count || model.vertex_count || 0).toLocaleString()} 点`
}

async function downloadModel(id: number) {
  if (downloadingId.value !== null) return
  downloadingId.value = id
  try {
    await modelApi.download(id)
  } catch (e) {
    ElMessage.error(`下载失败：${errMsg(e)}`)
  } finally {
    downloadingId.value = null
  }
}

function markThumbnailFailed(id: number) {
  if (thumbs.value[id]) {
    URL.revokeObjectURL(thumbs.value[id])
    delete thumbs.value[id]
  }
  failedThumbs.add(id)
}

async function retryThumbnail(id: number) {
  if (pendingThumbs.has(id) || lifetime.signal.aborted) return
  failedThumbs.delete(id)
  pendingThumbs.add(id)
  try {
    const url = await imageApi.thumbnailUrl(id, lifetime.signal)
    if (lifetime.signal.aborted || !project.value?.images.some((image) => image.id === id)) {
      URL.revokeObjectURL(url)
    } else {
      thumbs.value[id] = url
    }
  } catch {
    if (!lifetime.signal.aborted) markThumbnailFailed(id)
  } finally {
    pendingThumbs.delete(id)
  }
}

async function loadThumbnails(images: ImageBrief[]) {
  const ids = new Set(images.map((image) => image.id))
  for (const key of Object.keys(thumbs.value)) {
    const id = Number(key)
    if (!ids.has(id)) {
      URL.revokeObjectURL(thumbs.value[id])
      delete thumbs.value[id]
    }
  }
  const queue = images.filter((image) => image.has_thumbnail && !thumbs.value[image.id] && !failedThumbs.has(image.id))
  await Promise.all(Array.from({ length: Math.min(6, queue.length) }, async () => {
    for (let image = queue.shift(); image && !lifetime.signal.aborted; image = queue.shift()) {
      await retryThumbnail(image.id)
    }
  }))
}

async function loadQualityNotes(images: ImageBrief[]) {
  notesError.value = false
  if (!images.some((image) => image.quality_status === 'warning' || image.quality_status === 'invalid')) return
  try {
    const rows = await imageApi.list(Number(props.id), lifetime.signal)
    qualityNotes.value = Object.fromEntries(rows.map((image) => [image.id, image.quality_notes]))
  } catch {
    notesError.value = true
  }
}

async function loadAll() {
  loading.value = true
  loadError.value = ''
  const id = Number(props.id)
  try {
    project.value = await projectApi.get(id)
    if (lifetime.signal.aborted) return
    const images = project.value.images
    void loadThumbnails(images)
    const [jobResult, modelResult] = await Promise.allSettled([jobApi.list(id), modelApi.list(id), loadQualityNotes(images)])
    jobsError.value = jobResult.status === 'rejected'
    modelsError.value = modelResult.status === 'rejected'
    if (jobResult.status === 'fulfilled') jobs.value = jobResult.value
    if (modelResult.status === 'fulfilled') models.value = modelResult.value
  } catch (e) {
    loadError.value = `项目加载失败：${errMsg(e)}`
  } finally {
    loading.value = false
  }
}

function* uploadBatches(entries: UploadEntry[]) {
  let batch: UploadEntry[] = []
  let bytes = 0
  const names = new Set<string>()
  for (const entry of entries) {
    // Partial errors identify the original multipart filename, not its index.
    if (batch.length && (batch.length >= MAX_BATCH_FILES || bytes + entry.file.size > MAX_BATCH_BYTES || names.has(entry.file.name))) {
      yield batch
      batch = []
      bytes = 0
      names.clear()
    }
    batch.push(entry)
    bytes += entry.file.size
    names.add(entry.file.name)
  }
  if (batch.length) yield batch
}

function onFilePick(event: Event) {
  const input = event.target as HTMLInputElement
  const entries = Array.from(input.files || [], (file) => ({ id: ++nextUploadId, file }))
  input.value = ''
  void uploadFiles(entries)
}

function removeUploadFailure(id: number) {
  uploadFailures.value = uploadFailures.value.filter((entry) => entry.id !== id)
}

async function uploadFiles(entries: UploadEntry[]) {
  if (!entries.length || uploading.value || qcLoading.value) return
  const request = new AbortController()
  uploadRequest = request
  const weight = ({ file }: UploadEntry) => Math.max(1, file.size)
  const bytes = (batch: UploadEntry[]) => batch.reduce((sum, entry) => sum + weight(entry), 0)
  const total = bytes(entries)
  const retryIds = new Set(entries.map((entry) => entry.id))
  uploadFailures.value = uploadFailures.value.filter((entry) => !retryIds.has(entry.id))
  let processed = 0
  let uploaded = 0
  let failed = 0
  let completed = 0
  const fail = (entry: UploadEntry, reason: string) => {
    uploadFailures.value.push({ ...entry, reason })
    failed++
  }
  uploading.value = true
  qualityError.value = ''
  uploadPct.value = 0
  uploadSummary.value = `上传中：${completed}/${entries.length} 张已处理`
  try {
    for (const batch of uploadBatches(entries)) {
      if (request.signal.aborted) return
      const batchBytes = bytes(batch)
      try {
        const result = await imageApi.upload(Number(props.id), batch.map(({ file }) => file), (fraction) => {
          uploadPct.value = Math.min(99, Math.floor(100 * (processed + batchBytes * fraction) / total))
        }, request.signal)
        if (request.signal.aborted) return
        const errors = new Map((result.partial_errors || []).map((error) => [error.filename, error.error]))
        const confirmed = batch.length - errors.size === result.items.length &&
          [...errors.keys()].every((name) => batch.some(({ file }) => file.name === name))
        for (const entry of batch) {
          if (errors.has(entry.file.name)) fail(entry, errors.get(entry.file.name) || '上传失败')
          else if (confirmed) uploaded++
          else fail(entry, '服务器未确认此文件的上传结果，请核对图片列表后重试')
        }
      } catch (e) {
        if (request.signal.aborted) return
        const reason = batch.length > 1 ? `该批未确认上传结果：${errMsg(e)}` : errMsg(e)
        for (const entry of batch) fail(entry, reason)
      }
      processed += batchBytes
      completed += batch.length
      uploadPct.value = Math.floor(100 * processed / total)
      uploadSummary.value = `上传中：${completed}/${entries.length} 张已处理 · 成功 ${uploaded} · 未成功 ${failed}`
    }
    if (uploaded > 0) await runQualityCheck()
    if (!request.signal.aborted) await loadAll()
    if (!request.signal.aborted) uploadSummary.value = `上传处理完成：成功 ${uploaded} 张 · 未成功 ${failed} 张`
  } finally {
    if (uploadRequest === request) uploadRequest = undefined
    uploading.value = false
  }
}

async function onDeleteImage(img: ImageBrief) {
  try {
    await ElMessageBox.confirm(`删除图片「${img.original_filename}」？`, '确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    deletingImage.value = img.id
    await imageApi.remove(img.id)
    await loadAll()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    deletingImage.value = null
  }
}

async function runQualityCheck() {
  qcLoading.value = true
  qualityError.value = ''
  try {
    return await imageApi.qualityCheck(Number(props.id))
  } catch (e) {
    qualityError.value = `质量检查失败：${errMsg(e)}。可以重新运行检查。`
  } finally {
    qcLoading.value = false
  }
}

async function onQualityCheck() {
  if (uploading.value || qcLoading.value) return
  const result = await runQualityCheck()
  if (result) ElMessage.success(`质量检查完成，检查了 ${result.checked} 张待检照片`)
  await loadAll()
}

async function onSubmitJob() {
  if (submitting.value || !canSubmitJob.value) return
  submitting.value = true
  submitError.value = ''
  try {
    const data = { ...jobForm.value, enable_mesh: jobForm.value.enable_dense && jobForm.value.enable_mesh }
    const job = await jobApi.create(Number(props.id), data)
    ElMessage.success('任务已提交')
    jobDialogVisible.value = false
    await router.push({ name: 'job-detail', params: { id: job.id } })
  } catch (e) {
    submitError.value = errMsg(e)
    await loadAll()
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  await loadAll()
  await nextTick()
  if (route.hash === '#project-models') document.getElementById('project-models')?.scrollIntoView()
})
onBeforeUnmount(() => {
  uploadRequest?.abort()
  lifetime.abort()
  for (const url of Object.values(thumbs.value)) URL.revokeObjectURL(url)
})
</script>

<style scoped>
.back-link { display: inline-block; margin: 0 0 13px; font-size: 14px; }
.workspace-empty .back-link { margin: 0 12px; }
.detail-hero { display: flex; justify-content: space-between; align-items: flex-end; gap: 20px; padding: clamp(24px, 4vw, 42px); }
.detail-hero p { overflow-wrap: anywhere; }
.project-metrics { display: grid; grid-template-columns: repeat(3, minmax(52px, 1fr)); gap: 14px; flex: none; margin: 0; }
.project-metrics div { border-left: 1px solid #88ae9e; padding-left: 12px; }
.project-metrics dt { font-size: 12px; color: #daeee2; }
.project-metrics dd { margin: 4px 0 0; font-size: 25px; font-weight: 700; }
.next-action { margin: 16px 0; padding: 18px 21px; border: 1px solid #bbd6c8; border-radius: 14px; background: #eaf3ec; display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.next-action h2, .card-head h2 { margin: 0; font-size: 18px; }
.next-action p, .card-head p { margin: 5px 0 0; color: var(--workspace-muted); font-size: 13px; line-height: 1.55; }
.next-buttons, .card-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.next-buttons a, .project-nav a { font-size: 14px; font-weight: 650; }
.card-actions .el-button { margin: 0; }
.project-nav { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 20px; margin-bottom: 16px; }
.project-nav a { text-decoration: none; }
.project-nav a:hover { text-decoration: underline; }
.project-nav .el-button { margin-inline-start: auto; }
.section { margin-bottom: 16px; scroll-margin-top: 12px; }
.card-head { display: flex; flex-wrap: wrap; gap: 10px; justify-content: space-between; align-items: center; }
.load-alert { margin: 12px 0; }
@media (max-width: 660px) {
  .detail-hero, .next-action { flex-direction: column; align-items: flex-start; }
  .project-nav .el-button { margin-inline-start: 0; }
}
.upload-summary { margin-bottom: 12px; color: var(--el-text-color-regular); font-size: 13px; }
.upload-failures { list-style: none; padding: 0; margin: 0 0 12px; }
.upload-failures li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 6px 0; }
.upload-failures span { overflow-wrap: anywhere; color: var(--el-text-color-regular); }
.upload-failures .el-button { margin: 0; }
.thumb-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 145px), 1fr));
  gap: 12px;
}
.thumb-item { text-align: left; min-width: 0; border: 1px solid var(--workspace-line); border-radius: 10px; padding: 7px; }
.thumb-box {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  border-radius: 6px;
  overflow: hidden;
  background: #eef1f6;
  display: flex;
  align-items: center;
  justify-content: center;
}
.thumb-box img { width: 100%; height: 100%; object-fit: cover; }
.thumb-loading { color: #c0c4cc; font-size: 24px; }
.qtag { position: absolute; top: 4px; left: 4px; }
.thumb-name {
  font-size: 12px;
  color: #303133;
  margin-top: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.thumb-meta { font-size: 11px; color: var(--workspace-muted); }
.thumb-note { margin: 5px 0; font-size: 12px; color: #85421c; line-height: 1.45; overflow-wrap: anywhere; }
.thumb-placeholder, .thumb-retry { color: var(--workspace-muted); font-size: 12px; }
.thumb-retry { border: 0; background: transparent; color: var(--workspace-accent); text-decoration: underline; cursor: pointer; }
.empty { text-align: center; color: #909399; padding: 30px 0; }
.hint { font-size: 12px; color: #909399; margin-left: 10px; }
</style>
