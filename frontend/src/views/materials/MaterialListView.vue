<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as coursesApi from '@/api/courses'
import { downloadMaterial, listMaterials, offlineMaterial, restoreMaterial, retryMaterial } from '@/api/materials'
import type { FileExt, Material, MaterialStatus } from '@/types/api'

const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.id)

const loading = ref(false)
const error = ref('')
const myRole = ref<string | null>(null)
const items = ref<Material[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)

const keyword = ref('')
const fileType = ref<FileExt | ''>('')
const statusFilter = ref<MaterialStatus | ''>('')

// 课程角色来自课程详情 my_course_role；仅控制入口展示，越权操作由后端拒绝
const canManage = computed(() => myRole.value === 'instructor' || myRole.value === 'assistant')
const isStudent = computed(() => myRole.value === 'student')

const statusOptions: Array<{ value: MaterialStatus; label: string }> = [
  { value: 'processing', label: '处理中' },
  { value: 'available', label: '已发布' },
  { value: 'failed', label: '解析失败' },
  { value: 'offlined', label: '已下架' },
]

const typeLabels: Record<FileExt, string> = {
  pdf: 'PDF',
  docx: 'DOCX',
  txt: 'TXT',
  md: 'Markdown',
}

const statusTagTypes: Record<MaterialStatus, 'warning' | 'success' | 'danger' | 'info'> = {
  processing: 'warning',
  available: 'success',
  failed: 'danger',
  offlined: 'info',
}

const statusLabels: Record<MaterialStatus, string> = {
  processing: '处理中',
  available: '已发布',
  failed: '解析失败',
  offlined: '已下架',
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

async function loadCourseRole(): Promise<void> {
  try {
    const course = await coursesApi.getCourse(courseId)
    myRole.value = course.my_course_role ?? null
  } catch {
    // 课程详情不可用时退化为只读视图；后端仍会对每个接口做课程角色校验
    myRole.value = null
  }
}

async function loadMaterials(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const response = await listMaterials(courseId, {
      page: page.value,
      page_size: pageSize.value,
      q: keyword.value.trim() || undefined,
      type: fileType.value || undefined,
      status: canManage.value && statusFilter.value ? statusFilter.value : undefined,
    })
    items.value = response.items
    total.value = response.total
  } catch (err) {
    error.value = err instanceof Error ? err.message : '资料列表加载失败'
  } finally {
    loading.value = false
  }
}

function handleSearch(): void {
  page.value = 1
  void loadMaterials()
}

function handleFilterChange(): void {
  page.value = 1
  void loadMaterials()
}

function handlePageChange(nextPage: number): void {
  page.value = nextPage
  void loadMaterials()
}

async function handleDownload(row: Material): Promise<void> {
  try {
    const blob = await downloadMaterial(row.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = row.original_filename || `${row.title}.${row.file_ext}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '下载失败')
  }
}

async function handleOffline(row: Material): Promise<void> {
  try {
    await offlineMaterial(row.id)
    ElMessage.success('资料已下架')
    await loadMaterials()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '下架失败')
  }
}

async function handleRestore(row: Material): Promise<void> {
  try {
    const updated = await restoreMaterial(row.id)
    ElMessage.success(
      updated.status === 'processing' ? '资料正在重建索引，稍后自动完成' : '资料已恢复发布',
    )
    await loadMaterials()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '恢复失败')
  }
}

async function handleRetry(row: Material): Promise<void> {
  try {
    await retryMaterial(row.id)
    ElMessage.success('已重新加入解析队列')
    await loadMaterials()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '重试失败')
  }
}

onMounted(async () => {
  await loadCourseRole()
  await loadMaterials()
})

watch(canManage, () => {
  // 角色就绪后重载一次：教师/助教可见全部状态
  if (myRole.value !== null) void loadMaterials()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1 class="page-title">课程资料</h1>
      <el-button v-if="canManage" type="primary" @click="router.push(`/courses/${courseId}/materials/upload`)">
        上传资料
      </el-button>
    </div>

    <div class="filter-bar">
      <el-input
        v-model="keyword"
        placeholder="按标题关键词筛选"
        clearable
        maxlength="100"
        class="filter-input"
        @keyup.enter="handleSearch"
      />
      <el-select v-model="fileType" placeholder="类型" clearable class="filter-select" @change="handleFilterChange">
        <el-option label="PDF" value="pdf" />
        <el-option label="DOCX" value="docx" />
        <el-option label="TXT" value="txt" />
        <el-option label="Markdown" value="md" />
      </el-select>
      <el-select
        v-if="canManage"
        v-model="statusFilter"
        placeholder="状态"
        clearable
        class="filter-select"
        @change="handleFilterChange"
      >
        <el-option v-for="option in statusOptions" :key="option.value" :label="option.label" :value="option.value" />
      </el-select>
      <el-button type="primary" plain @click="handleSearch">筛选</el-button>
    </div>

    <el-alert v-if="isStudent" type="info" :closable="false" show-icon class="student-hint">
      你正在以学生身份查看，仅显示已发布的资料。
    </el-alert>
    <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon />

    <el-table v-loading="loading" :data="items" class="material-table">
      <el-table-column label="标题" min-width="220">
        <template #default="{ row }">
          <el-link type="primary" @click="router.push(`/materials/${row.id}`)">{{ row.title }}</el-link>
        </template>
      </el-table-column>
      <el-table-column label="类型" width="90">
        <template #default="{ row }">{{ typeLabels[row.file_ext as FileExt] }}</template>
      </el-table-column>
      <el-table-column label="大小" width="100">
        <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="statusTagTypes[row.status as MaterialStatus]">{{ statusLabels[row.status as MaterialStatus] }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="失败原因" min-width="180">
        <template #default="{ row }">
          <span v-if="row.status === 'failed'" class="error-text">{{ row.error_message || '解析失败' }}</span>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
      <el-table-column label="上传时间" width="170">
        <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
      </el-table-column>
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="router.push(`/materials/${row.id}`)">查看</el-button>
          <el-button
            v-if="row.status === 'available'"
            link
            type="primary"
            @click="handleDownload(row)"
          >
            下载
          </el-button>
          <template v-if="canManage">
            <el-button
              v-if="row.status === 'available' || row.status === 'processing'"
              link
              type="warning"
              @click="handleOffline(row)"
            >
              下架
            </el-button>
            <el-button v-if="row.status === 'offlined'" link type="success" @click="handleRestore(row)">恢复</el-button>
            <el-button v-if="row.status === 'failed'" link type="danger" @click="handleRetry(row)">重试</el-button>
          </template>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="暂无资料" />
      </template>
    </el-table>

    <div class="pagination-bar">
      <el-pagination
        layout="total, prev, pager, next, sizes"
        :total="total"
        :current-page="page"
        :page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        @current-change="handlePageChange"
        @size-change="(size: number) => { pageSize = size; page = 1; void loadMaterials() }"
      />
    </div>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.filter-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.filter-input {
  width: 260px;
}

.filter-select {
  width: 140px;
}

.student-hint {
  margin-bottom: 12px;
}

.material-table {
  background: #fff;
}

.error-text {
  color: #dc2626;
}

.muted {
  color: #94a3b8;
}

.pagination-bar {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
