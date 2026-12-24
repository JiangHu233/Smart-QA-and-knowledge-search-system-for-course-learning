<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createUser, listUsers, updateUser } from '@/api/admin'
import type { PlatformRole, User, UserStatus } from '@/types/api'

const users = ref<User[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const query = ref('')
const loading = ref(true)
const error = ref('')

const showCreate = ref(false)
const createForm = reactive<{ username: string; email: string; password: string; role: PlatformRole }>({
  username: '',
  email: '',
  password: '',
  role: 'student',
})
const createError = ref('')
const creating = ref(false)

const roles: PlatformRole[] = ['student', 'teacher', 'assistant', 'admin']

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const res = await listUsers({
      page: page.value,
      page_size: pageSize,
      q: query.value.trim() || undefined,
    })
    users.value = res.items
    total.value = res.total
  } catch (err) {
    error.value = err instanceof Error ? err.message : '加载用户失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

function search(): void {
  page.value = 1
  void load()
}

async function handleCreate(): Promise<void> {
  const f = createForm
  if (f.username.trim().length < 3) {
    createError.value = '用户名至少 3 个字符'
    return
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.email.trim())) {
    createError.value = '请输入有效邮箱'
    return
  }
  if (f.password.length < 8 || !/[A-Za-z]/.test(f.password) || !/\d/.test(f.password)) {
    createError.value = '密码至少 8 位且含字母与数字'
    return
  }
  createError.value = ''
  creating.value = true
  try {
    await createUser({
      username: f.username.trim(),
      email: f.email.trim(),
      password: f.password,
      role: f.role,
    })
    ElMessage.success('账号创建成功')
    showCreate.value = false
    Object.assign(createForm, { username: '', email: '', password: '', role: 'student' })
    await load()
  } catch (err) {
    createError.value = err instanceof Error ? err.message : '创建失败'
    ElMessage.error(createError.value)
  } finally {
    creating.value = false
  }
}

async function changeRole(user: User, role: PlatformRole): Promise<void> {
  try {
    await updateUser(user.id, { role })
    ElMessage.success('角色已更新')
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '更新失败')
    await load()
  }
}

async function toggleStatus(user: User): Promise<void> {
  const next: UserStatus = user.status === 'active' ? 'disabled' : 'active'
  if (next === 'disabled') {
    try {
      await ElMessageBox.confirm(`确定禁用账号 ${user.username} 吗？其已登录令牌将立即失效。`, '禁用账号', {
        type: 'warning',
      })
    } catch {
      return
    }
  }
  try {
    await updateUser(user.id, { status: next })
    ElMessage.success(next === 'disabled' ? '账号已禁用' : '账号已启用')
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '操作失败')
  }
}

function roleLabel(role: PlatformRole): string {
  return { student: '学生', teacher: '教师', assistant: '助教', admin: '管理员' }[role] ?? role
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <h1 class="page-title">用户管理</h1>
      <button class="primary-btn" type="button" @click="showCreate = true">创建账号</button>
    </div>

    <div class="search-row">
      <input v-model="query" type="text" placeholder="按用户名或邮箱搜索" @keyup.enter="search" />
      <button class="secondary-btn" type="button" @click="search">搜索</button>
    </div>

    <p v-if="loading">加载中…</p>
    <p v-else-if="error" class="error-text">{{ error }}</p>
    <p v-else-if="users.length === 0" class="empty">没有匹配的用户。</p>

    <table v-else class="table">
      <thead>
        <tr>
          <th>ID</th>
          <th>用户名</th>
          <th>邮箱</th>
          <th>角色</th>
          <th>状态</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="user in users" :key="user.id">
          <td>{{ user.id }}</td>
          <td>{{ user.username }}</td>
          <td>{{ user.email }}</td>
          <td>
            <select :value="user.role" @change="changeRole(user, ($event.target as HTMLSelectElement).value as PlatformRole)">
              <option v-for="role in roles" :key="role" :value="role">{{ roleLabel(role) }}</option>
            </select>
          </td>
          <td>
            <span class="status" :class="user.status">{{ user.status === 'active' ? '正常' : '已禁用' }}</span>
          </td>
          <td>
            <button class="link-btn" type="button" @click="toggleStatus(user)">
              {{ user.status === 'active' ? '禁用' : '启用' }}
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <div class="pager">
      <button class="secondary-btn" type="button" :disabled="page <= 1" @click="page--; load()">上一页</button>
      <span>第 {{ page }} 页 / 共 {{ Math.max(1, Math.ceil(total / pageSize)) }} 页（{{ total }} 人）</span>
      <button
        class="secondary-btn"
        type="button"
        :disabled="page >= Math.ceil(total / pageSize)"
        @click="page++; load()"
      >
        下一页
      </button>
    </div>

    <div v-if="showCreate" class="panel-mask" @click.self="showCreate = false">
      <div class="panel">
        <h2>创建账号</h2>
        <label class="field"><span>用户名</span><input v-model="createForm.username" type="text" /></label>
        <label class="field"><span>邮箱</span><input v-model="createForm.email" type="email" /></label>
        <label class="field"><span>初始密码（≥8 位，含字母与数字）</span><input v-model="createForm.password" type="text" /></label>
        <label class="field">
          <span>平台角色</span>
          <select v-model="createForm.role">
            <option v-for="role in roles" :key="role" :value="role">{{ roleLabel(role) }}</option>
          </select>
        </label>
        <p v-if="createError" class="form-error">{{ createError }}</p>
        <div class="panel-actions">
          <button class="secondary-btn" type="button" @click="showCreate = false">取消</button>
          <button class="primary-btn" type="button" :disabled="creating" @click="handleCreate">
            {{ creating ? '创建中…' : '创建' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.search-row {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}
.search-row input {
  width: 260px;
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
.table select {
  padding: 4px 8px;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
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
  color: #991b1b;
  background: #fee2e2;
}
.link-btn {
  padding: 2px 8px;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  background: #fff;
  font-size: 12px;
  cursor: pointer;
}
.pager {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 18px;
  font-size: 13px;
  color: #475569;
}
.primary-btn,
.secondary-btn {
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
}
.primary-btn {
  border: 0;
  color: #fff;
  background: #1e3a5f;
}
.secondary-btn {
  border: 1px solid #cbd5e1;
  background: #fff;
}
.primary-btn:disabled,
.secondary-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.panel-mask {
  position: fixed;
  inset: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(15, 23, 42, 0.4);
}
.panel {
  width: 400px;
  padding: 24px;
  border-radius: 10px;
  background: #fff;
}
.panel h2 {
  margin: 0 0 16px;
  font-size: 18px;
}
.field {
  display: block;
  margin-bottom: 14px;
  font-size: 13px;
  color: #374151;
}
.field span {
  display: block;
  margin-bottom: 6px;
}
.field input,
.field select {
  width: 100%;
  padding: 9px 11px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 14px;
}
.panel-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
.form-error {
  margin: 0 0 8px;
  color: #dc2626;
  font-size: 13px;
}
</style>
