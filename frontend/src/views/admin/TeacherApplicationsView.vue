<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ApiClientError } from '@/api/http'
import { listTeacherApplications, reviewTeacherApplication } from '@/api/admin'
import type { TeacherApplication } from '@/types/api'

const apps = ref<TeacherApplication[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const statusFilter = ref<'pending' | 'approved' | 'rejected' | undefined>(undefined)
const loading = ref(true)
const error = ref('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const res = await listTeacherApplications({
      page: page.value,
      page_size: pageSize,
      status: statusFilter.value,
    })
    apps.value = res.items
    total.value = res.total
  } catch (err) {
    error.value = err instanceof Error ? err.message : '加载申请失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

function changeFilter(): void {
  page.value = 1
  void load()
}

async function review(app: TeacherApplication, decision: 'approve' | 'reject'): Promise<void> {
  const verb = decision === 'approve' ? '通过' : '拒绝'
  try {
    await ElMessageBox.confirm(
      decision === 'approve'
        ? `通过后，${app.user_id} 号用户将升级为教师，确定？`
        : `确定拒绝该申请吗？用户可修改理由后重新申请。`,
      `${verb}申请`,
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await reviewTeacherApplication(app.id, decision)
    ElMessage.success(`已${verb}`)
    await load()
  } catch (err) {
    if (err instanceof ApiClientError && err.code === 'APPLICATION_ALREADY_REVIEWED') {
      ElMessage.warning('该申请已被处理，列表已刷新')
      await load()
      return
    }
    ElMessage.error(err instanceof Error ? err.message : '操作失败')
  }
}

function statusText(status: string): string {
  return { pending: '待审核', approved: '已通过', rejected: '已拒绝' }[status] ?? status
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <h1 class="page-title">教师申请审核</h1>
      <select v-model="statusFilter" @change="changeFilter">
        <option :value="undefined">全部状态</option>
        <option value="pending">待审核</option>
        <option value="approved">已通过</option>
        <option value="rejected">已拒绝</option>
      </select>
    </div>

    <p v-if="loading">加载中…</p>
    <p v-else-if="error" class="error-text">{{ error }}</p>
    <p v-else-if="apps.length === 0" class="empty">暂无申请。</p>

    <table v-else class="table">
      <thead>
        <tr>
          <th>ID</th>
          <th>申请用户 ID</th>
          <th>申请理由</th>
          <th>状态</th>
          <th>提交时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="app in apps" :key="app.id">
          <td>{{ app.id }}</td>
          <td>{{ app.user_id }}</td>
          <td class="reason">{{ app.reason || '—' }}</td>
          <td>
            <span class="status" :class="app.status">{{ statusText(app.status) }}</span>
          </td>
          <td>{{ new Date(app.created_at).toLocaleString('zh-CN') }}</td>
          <td>
            <template v-if="app.status === 'pending'">
              <button class="link-btn ok" type="button" @click="review(app, 'approve')">通过</button>
              <button class="link-btn danger" type="button" @click="review(app, 'reject')">拒绝</button>
            </template>
            <span v-else class="muted">已处理</span>
          </td>
        </tr>
      </tbody>
    </table>

    <div class="pager">
      <button class="secondary-btn" type="button" :disabled="page <= 1" @click="page--; load()">上一页</button>
      <span>第 {{ page }} 页 / 共 {{ Math.max(1, Math.ceil(total / pageSize)) }} 页（{{ total }} 条）</span>
      <button
        class="secondary-btn"
        type="button"
        :disabled="page >= Math.ceil(total / pageSize)"
        @click="page++; load()"
      >
        下一页
      </button>
    </div>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.toolbar select {
  padding: 8px 11px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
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
.reason {
  max-width: 320px;
  color: #334155;
}
.status {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
}
.status.pending {
  color: #92400e;
  background: #fef3c7;
}
.status.approved {
  color: #166534;
  background: #dcfce7;
}
.status.rejected {
  color: #991b1b;
  background: #fee2e2;
}
.link-btn {
  padding: 4px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  background: #fff;
  font-size: 13px;
  cursor: pointer;
  margin-right: 6px;
}
.link-btn.ok {
  color: #166534;
  border-color: #86efac;
}
.link-btn.danger {
  color: #b91c1c;
  border-color: #fca5a5;
}
.muted {
  color: #94a3b8;
  font-size: 13px;
}
.pager {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 18px;
  font-size: 13px;
  color: #475569;
}
.secondary-btn {
  padding: 8px 14px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #fff;
  font-size: 14px;
  cursor: pointer;
}
.secondary-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
