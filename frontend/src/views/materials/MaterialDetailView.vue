<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as coursesApi from '@/api/courses'
import {
  downloadMaterial,
  getMaterial,
  offlineMaterial,
  restoreMaterial,
  retryMaterial,
} from '@/api/materials'
import type { FileExt, Material, MaterialStatus } from '@/types/api'

const route = useRoute()
const router = useRouter()
const materialId = Number(route.params.id)

const loading = ref(true)
const error = ref('')
const material = ref<Material | null>(null)
const myRole = ref<string | null>(null)
const acting = ref(false)

const canManage = computed(() => myRole.value === 'instructor' || myRole.value === 'assistant')

const statusLabels: Record<MaterialStatus, string> = {
  processing: '处理中',
  available: '已发布',
  failed: '解析失败',
  offlined: '已下架',
}

const statusTagTypes: Record<MaterialStatus, 'warning' | 'success' | 'danger' | 'info'> = {
  processing: 'warning',
  available: 'success',
  failed: 'danger',
  offlined: 'info',
}

const typeLabels: Record<FileExt, string> = {
  pdf: 'PDF',
  docx: 'DOCX',
  txt: 'TXT',
  md: 'Markdown',
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function formatTime(value: string | null): string {
  return value ? new Date(value).toLocaleString() : '—'
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    material.value = await getMaterial(materialId)
    try {
      const course = await coursesApi.getCourse(material.value.course_id)
      myRole.value = course.my_course_role ?? null
    } catch {
      myRole.value = null // 课程详情不可用时隐藏管理操作，后端仍会校验
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '资料加载失败'
  } finally {
    loading.value = false
  }
}

async function handleDownload(): Promise<void> {
  if (!material.value) return
  try {
    const blob = await downloadMaterial(material.value.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = material.value.original_filename || `${material.value.title}.${material.value.file_ext}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '下载失败')
  }
}

async function withConfirm(message: string, action: () => Promise<void>): Promise<void> {
  try {
    await ElMessageBox.confirm(message, '操作确认', { type: 'warning' })
  } catch {
    return // 用户取消
  }
  acting.value = true
  try {
    await action()
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '操作失败')
  } finally {
    acting.value = false
  }
}

function handleOffline(): void {
  void withConfirm('下架后学生将无法查看与检索该资料，确定下架吗？', async () => {
    await offlineMaterial(materialId)
    ElMessage.success('资料已下架')
  })
}

function handleRestore(): void {
  void withConfirm('确认恢复发布该资料吗？索引缺失时将自动重新解析。', async () => {
    const updated = await restoreMaterial(materialId)
    ElMessage.success(
      updated.status === 'processing' ? '资料正在重建索引，稍后自动完成' : '资料已恢复发布',
    )
  })
}

function handleRetry(): void {
  void withConfirm('确认重新解析该资料吗？', async () => {
    await retryMaterial(materialId)
    ElMessage.success('已重新加入解析队列')
  })
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1 class="page-title">资料详情</h1>
      <el-button @click="router.back()">返回</el-button>
    </div>

    <el-skeleton v-if="loading" :rows="6" animated />
    <el-alert v-else-if="error" type="error" :title="error" :closable="false" show-icon />

    <template v-else-if="material">
      <el-alert
        v-if="material.status === 'failed'"
        type="error"
        :title="`解析失败：${material.error_message || '未知原因'}`"
        :closable="false"
        show-icon
        class="status-alert"
      />
      <el-alert
        v-else-if="material.status === 'processing'"
        type="warning"
        title="资料正在解析索引，稍后可刷新查看进度"
        :closable="false"
        show-icon
        class="status-alert"
      />
      <el-alert
        v-else-if="material.status === 'offlined'"
        type="info"
        title="资料已下架，学生不可见"
        :closable="false"
        show-icon
        class="status-alert"
      />

      <el-card class="detail-card">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="标题">{{ material.title }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="statusTagTypes[material.status]">{{ statusLabels[material.status] }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="说明" :span="2">{{ material.description || '—' }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ typeLabels[material.file_ext] }}</el-descriptions-item>
          <el-descriptions-item label="大小">{{ formatSize(material.size_bytes) }}</el-descriptions-item>
          <el-descriptions-item label="原始文件名">{{ material.original_filename }}</el-descriptions-item>
          <el-descriptions-item label="页数">{{ material.page_count ?? '—' }}</el-descriptions-item>
          <el-descriptions-item label="上传时间">{{ formatTime(material.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="索引时间">{{ formatTime(material.indexed_at) }}</el-descriptions-item>
        </el-descriptions>

        <div class="action-bar">
          <el-button
            type="primary"
            :disabled="material.status !== 'available'"
            @click="handleDownload"
          >
            下载原文件
          </el-button>
          <template v-if="canManage">
            <el-button
              v-if="material.status === 'available' || material.status === 'processing'"
              type="warning"
              :loading="acting"
              @click="handleOffline"
            >
              下架
            </el-button>
            <el-button
              v-if="material.status === 'offlined'"
              type="success"
              :loading="acting"
              @click="handleRestore"
            >
              恢复发布
            </el-button>
            <el-button
              v-if="material.status === 'failed'"
              type="danger"
              :loading="acting"
              @click="handleRetry"
            >
              重试解析
            </el-button>
          </template>
        </div>
        <p v-if="!canManage" class="muted">教师/助教可执行下架、恢复与重试操作。</p>
      </el-card>
    </template>
  </div>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.status-alert {
  margin-bottom: 16px;
}

.detail-card {
  max-width: 900px;
}

.action-bar {
  display: flex;
  gap: 12px;
  margin-top: 20px;
}

.muted {
  color: #94a3b8;
  font-size: 12px;
  margin: 12px 0 0;
}
</style>
