<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { addMember, getCourse, listMembers, removeMember } from '@/api/courses'
import { useAuthStore } from '@/stores/auth'
import type { CourseRole, Member } from '@/types/api'

const route = useRoute()
const auth = useAuthStore()
const courseId = computed(() => Number(route.params.id))

const members = ref<Member[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const loading = ref(true)
const error = ref('')
const myRole = ref<CourseRole | null>(null)

const canManage = computed(
  () => auth.user?.role === 'admin' || myRole.value === 'instructor',
)

const showAdd = ref(false)
const addForm = reactive<{ userId: number | null; courseRole: 'assistant' | 'student' }>({
  userId: null,
  courseRole: 'student',
})
const addError = ref('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [course, res] = await Promise.all([
      getCourse(courseId.value),
      listMembers(courseId.value, { page: page.value, page_size: pageSize }),
    ])
    myRole.value = course.my_course_role ?? null
    members.value = res.items
    total.value = res.total
  } catch (err) {
    error.value = err instanceof Error ? err.message : '加载成员失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function handleAdd(): Promise<void> {
  if (!addForm.userId || addForm.userId < 1) {
    addError.value = '请输入有效的用户 ID'
    return
  }
  addError.value = ''
  try {
    await addMember(courseId.value, { user_id: addForm.userId, course_role: addForm.courseRole })
    ElMessage.success('成员已添加')
    showAdd.value = false
    addForm.userId = null
    await load()
  } catch (err) {
    addError.value = err instanceof Error ? err.message : '添加失败'
    ElMessage.error(addError.value)
  }
}

async function handleReapprove(member: Member): Promise<void> {
  const nextRole = (member.course_role === 'instructor' ? 'student' : member.course_role) as
    | 'student'
    | 'assistant'
  try {
    await addMember(courseId.value, { user_id: member.user_id, course_role: nextRole })
    ElMessage.success('已重新批准该成员')
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '操作失败')
  }
}

async function handleRemove(member: Member): Promise<void> {
  try {
    await ElMessageBox.confirm(`确定移除成员 ${member.username} 吗？`, '移除成员', { type: 'warning' })
  } catch {
    return
  }
  try {
    await removeMember(courseId.value, member.user_id)
    ElMessage.success('已移除成员')
    await load()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '移除失败')
  }
}

function roleLabel(role: CourseRole): string {
  return { instructor: '教师', assistant: '助教', student: '学生' }[role] ?? role
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <h1 class="page-title">课程成员</h1>
      <button v-if="canManage" class="primary-btn" type="button" @click="showAdd = true">添加成员</button>
    </div>

    <p v-if="loading">加载中…</p>
    <p v-else-if="error" class="error-text">{{ error }}</p>
    <p v-else-if="members.length === 0" class="empty">暂无成员。</p>

    <table v-else class="table">
      <thead>
        <tr>
          <th>用户ID</th>
          <th>用户名</th>
          <th>课程角色</th>
          <th>状态</th>
          <th>加入时间</th>
          <th v-if="canManage">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="member in members" :key="member.user_id">
          <td>{{ member.user_id }}</td>
          <td>{{ member.username }}</td>
          <td>{{ roleLabel(member.course_role) }}</td>
          <td>
            <span class="status" :class="member.status">
              {{ member.status === 'active' ? '在课' : '已退出' }}
            </span>
          </td>
          <td>{{ new Date(member.joined_at).toLocaleString('zh-CN') }}</td>
          <td v-if="canManage">
            <button
              v-if="member.status === 'left' && member.course_role !== 'instructor'"
              class="link-btn"
              type="button"
              @click="handleReapprove(member)"
            >
              重新批准
            </button>
            <button
              v-if="member.status === 'active' && member.course_role !== 'instructor'"
              class="link-btn danger"
              type="button"
              @click="handleRemove(member)"
            >
              移除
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

    <div v-if="showAdd" class="panel-mask" @click.self="showAdd = false">
      <div class="panel">
        <h2>添加成员</h2>
        <p class="panel-note">添加助教要求该账号的平台角色为助教；对已退出成员将直接恢复为在课。</p>
        <label class="field"><span>用户 ID</span><input v-model.number="addForm.userId" type="number" min="1" /></label>
        <label class="field">
          <span>课程角色</span>
          <select v-model="addForm.courseRole">
            <option value="student">学生</option>
            <option value="assistant">助教</option>
          </select>
        </label>
        <p v-if="addError" class="form-error">{{ addError }}</p>
        <div class="panel-actions">
          <button class="secondary-btn" type="button" @click="showAdd = false">取消</button>
          <button class="primary-btn" type="button" @click="handleAdd">添加</button>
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
.status {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
}
.status.active {
  color: #166534;
  background: #dcfce7;
}
.status.left {
  color: #64748b;
  background: #e2e8f0;
}
.link-btn {
  padding: 2px 8px;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  background: #fff;
  font-size: 12px;
  cursor: pointer;
}
.link-btn.danger {
  border-color: #fca5a5;
  color: #b91c1c;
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
  margin: 0 0 10px;
  font-size: 18px;
}
.panel-note {
  margin: 0 0 14px;
  color: #64748b;
  font-size: 13px;
  line-height: 1.5;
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
  margin-top: 8px;
}
.form-error {
  margin: 0 0 8px;
  color: #dc2626;
  font-size: 13px;
}
</style>
