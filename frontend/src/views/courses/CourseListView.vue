<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createCourse, joinCourse, listCourses } from '@/api/courses'
import { useAuthStore } from '@/stores/auth'
import type { Course } from '@/types/api'

const auth = useAuthStore()
const router = useRouter()

const courses = ref<Course[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const loading = ref(false)

const canCreate = computed(() => {
  const role = auth.user?.role
  return role === 'teacher' || role === 'admin'
})

const showCreate = ref(false)
const showJoin = ref(false)
const createForm = reactive({ name: '', code: '', description: '' })
const createError = ref('')
const creating = ref(false)
const joinCode = ref('')
const joinError = ref('')
const joining = ref(false)

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await listCourses({ page: page.value, page_size: pageSize })
    courses.value = res.items
    total.value = res.total
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '加载课程失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function handleCreate(): Promise<void> {
  if (!createForm.name.trim() || !createForm.code.trim()) {
    createError.value = '课程名称与课程编码不能为空'
    return
  }
  createError.value = ''
  creating.value = true
  try {
    const course = await createCourse({
      name: createForm.name.trim(),
      code: createForm.code.trim(),
      description: createForm.description.trim() || null,
    })
    ElMessage.success('课程创建成功')
    showCreate.value = false
    createForm.name = ''
    createForm.code = ''
    createForm.description = ''
    router.push(`/courses/${course.id}`)
  } catch (err) {
    createError.value = err instanceof Error ? err.message : '创建失败'
    ElMessage.error(createError.value)
  } finally {
    creating.value = false
  }
}

async function handleJoin(): Promise<void> {
  if (!joinCode.value.trim()) {
    joinError.value = '请输入邀请码'
    return
  }
  joinError.value = ''
  joining.value = true
  try {
    const result = await joinCourse(joinCode.value.trim())
    if (result.already_member) {
      ElMessage.info('您已是该课程成员')
    } else {
      ElMessage.success(`已加入课程：${result.course_name}`)
    }
    joinCode.value = ''
    showJoin.value = false
    await load()
  } catch (err) {
    joinError.value = err instanceof Error ? err.message : '加入失败'
    ElMessage.error(joinError.value)
  } finally {
    joining.value = false
  }
}

function roleLabel(role?: string | null): string {
  const map: Record<string, string> = { instructor: '教师', assistant: '助教', student: '学生' }
  return (role ? map[role] : '') || '—'
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <h1 class="page-title">我的课程</h1>
      <div class="actions">
        <button class="secondary-btn" type="button" @click="showJoin = true">加入课程</button>
        <button v-if="canCreate" class="primary-btn" type="button" @click="showCreate = true">
          创建课程
        </button>
      </div>
    </div>

    <p v-if="!loading && courses.length === 0" class="empty">还没有加入任何课程。</p>

    <div class="course-grid" v-loading="loading">
      <div v-for="course in courses" :key="course.id" class="course-card" @click="router.push(`/courses/${course.id}`)">
        <div class="course-head">
          <span class="course-name">{{ course.name }}</span>
          <span class="badge" :class="course.my_course_role">{{ roleLabel(course.my_course_role) }}</span>
        </div>
        <div class="course-code">课程编码：{{ course.code }}</div>
        <div v-if="course.description" class="course-desc">{{ course.description }}</div>
      </div>
    </div>

    <div class="pager">
      <button class="secondary-btn" type="button" :disabled="page <= 1" @click="page--; load()">上一页</button>
      <span>第 {{ page }} 页 / 共 {{ Math.max(1, Math.ceil(total / pageSize)) }} 页（{{ total }} 门）</span>
      <button
        class="secondary-btn"
        type="button"
        :disabled="page >= Math.ceil(total / pageSize)"
        @click="page++; load()"
      >
        下一页
      </button>
    </div>

    <!-- 建课面板 -->
    <div v-if="showCreate" class="panel-mask" @click.self="showCreate = false">
      <div class="panel">
        <h2>创建课程</h2>
        <label class="field"><span>课程名称</span><input v-model="createForm.name" type="text" /></label>
        <label class="field"><span>课程编码（同一教师下唯一）</span><input v-model="createForm.code" type="text" /></label>
        <label class="field"><span>课程简介</span><textarea v-model="createForm.description" rows="3" /></label>
        <p v-if="createError" class="form-error">{{ createError }}</p>
        <div class="panel-actions">
          <button class="secondary-btn" type="button" @click="showCreate = false">取消</button>
          <button class="primary-btn" type="button" :disabled="creating" @click="handleCreate">
            {{ creating ? '创建中…' : '创建' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 加入课程面板 -->
    <div v-if="showJoin" class="panel-mask" @click.self="showJoin = false">
      <div class="panel">
        <h2>输入邀请码加入课程</h2>
        <label class="field"><span>邀请码</span><input v-model="joinCode" type="text" placeholder="例如 AbCdEfG1h2I" /></label>
        <p v-if="joinError" class="form-error">{{ joinError }}</p>
        <div class="panel-actions">
          <button class="secondary-btn" type="button" @click="showJoin = false">取消</button>
          <button class="primary-btn" type="button" :disabled="joining" @click="handleJoin">
            {{ joining ? '加入中…' : '加入' }}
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
.actions {
  display: flex;
  gap: 10px;
}
.empty {
  padding: 24px;
  color: #64748b;
}
.course-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
}
.course-card {
  padding: 16px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  cursor: pointer;
  transition: box-shadow 0.15s;
}
.course-card:hover {
  box-shadow: 0 4px 14px rgba(30, 58, 95, 0.15);
}
.course-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.course-name {
  font-size: 16px;
  font-weight: 600;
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
.course-code {
  margin-top: 8px;
  color: #475569;
  font-size: 13px;
}
.course-desc {
  margin-top: 6px;
  color: #64748b;
  font-size: 13px;
  line-height: 1.5;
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
  color: #1e293b;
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
  margin-top: 8px;
}
.form-error {
  margin: 0 0 8px;
  color: #dc2626;
  font-size: 13px;
}
</style>
