<script setup lang="ts">
import { ref } from 'vue'
import { ApiClientError } from '@/api/http'
import { submitTeacherApplication } from '@/api/auth'
import type { TeacherApplication } from '@/types/api'

const reason = ref('')
const submitting = ref(false)
const error = ref('')
const submitted = ref<TeacherApplication | null>(null)

async function handleSubmit(): Promise<void> {
  error.value = ''
  submitting.value = true
  try {
    submitted.value = await submitTeacherApplication(reason.value.trim() || undefined)
  } catch (err) {
    if (err instanceof ApiClientError && err.code === 'TEACHER_APPLICATION_PENDING') {
      error.value = '您已有待审核的教师申请，请等待管理员审核结果。'
    } else if (err instanceof ApiClientError && err.code === 'TEACHER_APPLICATION_FORBIDDEN') {
      error.value = '当前账号角色不可提交教师申请（仅学生可提交）。'
    } else {
      error.value = err instanceof Error ? err.message : '提交失败，请重试'
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page">
    <h1 class="page-title">教师角色申请</h1>
    <div class="card">
      <p class="desc">
        学生账号可提交教师角色申请，管理员审核通过后即可创建课程。若申请被拒，可修改理由后重新提交。
      </p>

      <div v-if="submitted" class="status-banner pending">
        申请已提交（编号 {{ submitted.id }}），当前状态：待审核。请等待管理员处理。
      </div>
      <div v-if="error" class="status-banner rejected">{{ error }}</div>

      <label class="field">
        <span>申请理由（可选）</span>
        <textarea v-model="reason" rows="4" maxlength="1000" placeholder="例如：本人需要开设「数据结构」课程并上传资料" />
      </label>
      <button class="primary-btn" type="button" :disabled="submitting" @click="handleSubmit">
        {{ submitting ? '提交中…' : '提交申请' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.card {
  max-width: 640px;
  padding: 24px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
}
.desc {
  margin: 0 0 16px;
  color: #475569;
  font-size: 14px;
  line-height: 1.6;
}
.field {
  display: block;
  margin-bottom: 16px;
  font-size: 13px;
  color: #374151;
}
.field span {
  display: block;
  margin-bottom: 6px;
}
.field textarea {
  width: 100%;
  padding: 10px 11px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-family: inherit;
  font-size: 14px;
  resize: vertical;
}
.primary-btn {
  padding: 9px 20px;
  border: 0;
  border-radius: 6px;
  color: #fff;
  background: #1e3a5f;
  cursor: pointer;
  font-size: 15px;
}
.primary-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.status-banner {
  margin-bottom: 16px;
  padding: 10px 14px;
  border-radius: 6px;
  font-size: 14px;
}
.status-banner.pending {
  color: #166534;
  background: #dcfce7;
}
.status-banner.rejected {
  color: #991b1b;
  background: #fee2e2;
}
</style>
