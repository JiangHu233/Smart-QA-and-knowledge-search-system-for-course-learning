<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getCourse, leaveCourse, updateCourse } from '@/api/courses'
import { useAuthStore } from '@/stores/auth'
import type { Course, CourseRole } from '@/types/api'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const courseId = computed(() => Number(route.params.id))
const course = ref<Course | null>(null)
const loading = ref(true)
const error = ref('')
const leaving = ref(false)

const isAdmin = computed(() => auth.user?.role === 'admin')
const courseRole = computed<CourseRole | null>(() => course.value?.my_course_role ?? null)
const isInstructor = computed(() => courseRole.value === 'instructor')
const canManageMembers = computed(() => isInstructor.value || courseRole.value === 'assistant' || isAdmin.value)
const canViewInvites = computed(() => isInstructor.value)
const canViewStats = computed(() => isInstructor.value || courseRole.value === 'assistant' || isAdmin.value)
const canLeave = computed(() =>
  courseRole.value === 'student' || courseRole.value === 'assistant',
)

const showEdit = ref(false)
const editForm = reactive({ name: '', code: '', description: '' })
const editError = ref('')
const saving = ref(false)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await getCourse(courseId.value)
    course.value = data
    editForm.name = data.name
    editForm.code = data.code
    editForm.description = data.description ?? ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : '加载课程失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function handleSave(): Promise<void> {
  if (!editForm.name.trim() || !editForm.code.trim()) {
    editError.value = '课程名称与课程编码不能为空'
    return
  }
  editError.value = ''
  saving.value = true
  try {
    course.value = await updateCourse(courseId.value, {
      name: editForm.name.trim(),
      code: editForm.code.trim(),
      description: editForm.description.trim() || null,
    })
    ElMessage.success('课程信息已更新')
    showEdit.value = false
  } catch (err) {
    editError.value = err instanceof Error ? err.message : '更新失败'
    ElMessage.error(editError.value)
  } finally {
    saving.value = false
  }
}

async function handleLeave(): Promise<void> {
  try {
    await ElMessageBox.confirm('退出后如需重新加入，需课程教师或管理员重新批准，确定退出？', '退出课程', {
      type: 'warning',
    })
  } catch {
    return
  }
  leaving.value = true
  try {
    await leaveCourse(courseId.value)
    ElMessage.success('已退出课程')
    router.push('/courses')
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '退出失败')
  } finally {
    leaving.value = false
  }
}

function roleLabel(role: CourseRole | null): string {
  if (!role) return '管理员视角'
  return { instructor: '教师', assistant: '助教', student: '学生' }[role]
}
</script>

<template>
  <div class="page">
    <p v-if="loading">加载中…</p>
    <p v-else-if="error" class="error-text">{{ error }}</p>
    <template v-else-if="course">
      <div class="toolbar">
        <div>
          <h1 class="page-title">{{ course.name }}</h1>
          <div class="meta">
            <span class="badge" :class="courseRole">{{ roleLabel(courseRole) }}</span>
            <span>课程编码：{{ course.code }}</span>
          </div>
        </div>
        <div class="actions">
          <button v-if="isInstructor" class="secondary-btn" type="button" @click="showEdit = true">编辑课程</button>
          <button v-if="canLeave" class="danger-btn" type="button" :disabled="leaving" @click="handleLeave">
            退出课程
          </button>
        </div>
      </div>

      <div v-if="course.description" class="desc-card">{{ course.description }}</div>

      <h2 class="section-title">课程功能</h2>
      <div class="entry-grid">
        <router-link class="entry" :to="`/courses/${courseId}/materials`">
          <span class="entry-title">课程资料</span>
          <span class="entry-desc">查看/上传课程资料</span>
        </router-link>
        <router-link class="entry" :to="`/courses/${courseId}/search`">
          <span class="entry-title">课程检索</span>
          <span class="entry-desc">全文关键词检索</span>
        </router-link>
        <router-link v-if="canManageMembers" class="entry" :to="`/courses/${courseId}/members`">
          <span class="entry-title">成员管理</span>
          <span class="entry-desc">添加/移除成员、重新批准</span>
        </router-link>
        <router-link v-if="canViewInvites" class="entry" :to="`/courses/${courseId}/invite-codes`">
          <span class="entry-title">邀请码管理</span>
          <span class="entry-desc">生成/停用/重置邀请码</span>
        </router-link>
        <router-link v-if="canViewStats" class="entry" :to="`/courses/${courseId}/dashboard`">
          <span class="entry-title">学习看板</span>
          <span class="entry-desc">资料/检索/活跃度统计</span>
        </router-link>
        <router-link v-if="canViewStats" class="entry" :to="`/courses/${courseId}/search-logs`">
          <span class="entry-title">学生检索明细</span>
          <span class="entry-desc">查看检索记录</span>
        </router-link>
      </div>
    </template>

    <div v-if="showEdit" class="panel-mask" @click.self="showEdit = false">
      <div class="panel">
        <h2>编辑课程</h2>
        <label class="field"><span>课程名称</span><input v-model="editForm.name" type="text" /></label>
        <label class="field"><span>课程编码</span><input v-model="editForm.code" type="text" /></label>
        <label class="field"><span>课程简介</span><textarea v-model="editForm.description" rows="3" /></label>
        <p v-if="editError" class="form-error">{{ editError }}</p>
        <div class="panel-actions">
          <button class="secondary-btn" type="button" @click="showEdit = false">取消</button>
          <button class="primary-btn" type="button" :disabled="saving" @click="handleSave">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}
.meta {
  display: flex;
  align-items: center;
  gap: 12px;
  color: #475569;
  font-size: 13px;
}
.badge {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  color: #fff;
}
.badge.instructor {
  background: #1e3a5f;
}
.badge.assistant {
  background: #b45309;
}
.badge.student {
  background: #0e7490;
}
.actions {
  display: flex;
  gap: 10px;
}
.desc-card {
  margin: 12px 0;
  padding: 14px 16px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  color: #334155;
  line-height: 1.6;
}
.section-title {
  margin: 20px 0 12px;
  font-size: 16px;
}
.entry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 14px;
}
.entry {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 16px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  text-decoration: none;
  color: inherit;
}
.entry:hover {
  box-shadow: 0 4px 14px rgba(30, 58, 95, 0.15);
}
.entry-title {
  font-weight: 600;
}
.entry-desc {
  color: #64748b;
  font-size: 13px;
}
.error-text {
  color: #dc2626;
}
.primary-btn,
.secondary-btn,
.danger-btn {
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
.danger-btn {
  border: 0;
  color: #fff;
  background: #b91c1c;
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
  width: 420px;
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
.field textarea {
  width: 100%;
  padding: 9px 11px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-family: inherit;
  font-size: 14px;
}
.field textarea {
  resize: vertical;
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
