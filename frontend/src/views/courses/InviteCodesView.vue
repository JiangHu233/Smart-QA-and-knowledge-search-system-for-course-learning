<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createInviteCode,
  disableInviteCode,
  listInviteCodes,
  resetInviteCode,
} from '@/api/courses'
import type { InviteCode } from '@/types/api'

const route = useRoute()
const courseId = computed(() => Number(route.params.id))
const codes = ref<InviteCode[]>([])
const loading = ref(true)
const error = ref('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    codes.value = await listInviteCodes(courseId.value)
  } catch (err) {
    error.value = err instanceof Error ? err.message : '加载邀请码失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function handleCreate(targetRole: 'student' | 'assistant'): Promise<void> {
  try {
    await createInviteCode(courseId.value, targetRole)
    ElMessage.success('邀请码已生成')
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '生成失败')
  }
}

async function handleDisable(code: InviteCode): Promise<void> {
  try {
    await disableInviteCode(courseId.value, code.id)
    ElMessage.success('邀请码已停用')
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '停用失败')
  }
}

async function handleReset(code: InviteCode): Promise<void> {
  try {
    await ElMessageBox.confirm('将停用当前邀请码并生成一个新码，确定继续？', '重置邀请码', {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await resetInviteCode(courseId.value, code.id)
    ElMessage.success('已生成新邀请码')
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '重置失败')
  }
}

async function copy(code: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(code)
    ElMessage.success('邀请码已复制')
  } catch {
    ElMessage.info(`邀请码：${code}`)
  }
}

function statusText(status: string): string {
  return { active: '有效', disabled: '已停用', expired: '已过期' }[status] ?? status
}

function expiresText(expiresAt: string): string {
  return new Date(expiresAt).toLocaleString('zh-CN')
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <h1 class="page-title">邀请码管理</h1>
      <div class="actions">
        <button class="secondary-btn" type="button" @click="handleCreate('student')">生成学生邀请码</button>
        <button class="secondary-btn" type="button" @click="handleCreate('assistant')">生成助教邀请码</button>
      </div>
    </div>
    <p class="note">邀请码有效期 7 天，不限制使用次数；used_count 仅作统计。</p>

    <p v-if="loading">加载中…</p>
    <p v-else-if="error" class="error-text">{{ error }}</p>
    <p v-else-if="codes.length === 0" class="empty">暂无邀请码，点击上方按钮生成。</p>

    <table v-else class="table">
      <thead>
        <tr>
          <th>邀请码</th>
          <th>目标角色</th>
          <th>状态</th>
          <th>过期时间</th>
          <th>使用次数</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="code in codes" :key="code.id">
          <td class="code-cell">
            <code>{{ code.code }}</code>
            <button class="link-btn" type="button" @click="copy(code.code)">复制</button>
          </td>
          <td>{{ code.target_role === 'assistant' ? '助教' : '学生' }}</td>
          <td>
            <span class="status" :class="code.status">{{ statusText(code.status) }}</span>
          </td>
          <td>{{ expiresText(code.expires_at) }}</td>
          <td>{{ code.used_count }}</td>
          <td>
            <button v-if="code.status === 'active'" class="link-btn" type="button" @click="handleDisable(code)">停用</button>
            <button v-if="code.status !== 'expired'" class="link-btn" type="button" @click="handleReset(code)">重置</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.actions {
  display: flex;
  gap: 10px;
}
.note {
  margin: 0 0 14px;
  color: #64748b;
  font-size: 13px;
}
.empty {
  padding: 24px;
  color: #64748b;
}
.error-text {
  color: #dc2626;
}
.table {
  width: 100%;
  border-collapse: collapse;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow: hidden;
}
.table th,
.table td {
  padding: 10px 12px;
  text-align: left;
  border-bottom: 1px solid #eef2f7;
  font-size: 14px;
}
.table th {
  background: #f8fafc;
  color: #475569;
}
.code-cell code {
  background: #f1f5f9;
  padding: 2px 6px;
  border-radius: 4px;
  font-family: monospace;
}
.link-btn {
  margin-left: 8px;
  padding: 2px 8px;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  background: #fff;
  font-size: 12px;
  cursor: pointer;
}
.status {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
}
.status.active {
  color: #166534;
  background: #dcfce7;
}
.status.disabled {
  color: #64748b;
  background: #e2e8f0;
}
.status.expired {
  color: #991b1b;
  background: #fee2e2;
}
.secondary-btn {
  padding: 8px 14px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #fff;
  font-size: 14px;
  cursor: pointer;
}
</style>
