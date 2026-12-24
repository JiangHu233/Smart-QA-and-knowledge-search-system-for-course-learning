<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { register } from '@/api/auth'

const router = useRouter()
const form = reactive({ username: '', email: '', password: '', confirm: '' })
const error = ref('')
const submitting = ref(false)

function validate(): string | null {
  if (form.username.trim().length < 3) return '用户名至少 3 个字符'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) return '请输入有效的邮箱地址'
  if (form.password.length < 8) return '密码至少 8 位'
  if (!/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
    return '密码需同时包含字母与数字'
  if (form.password !== form.confirm) return '两次输入的密码不一致'
  return null
}

async function handleSubmit(): Promise<void> {
  const message = validate()
  if (message) {
    error.value = message
    return
  }
  error.value = ''
  submitting.value = true
  try {
    await register({
      username: form.username.trim(),
      email: form.email.trim(),
      password: form.password,
    })
    ElMessage.success('注册成功，请使用新账号登录')
    router.push({ name: 'login' })
  } catch (err) {
    const msg = err instanceof Error ? err.message : '注册失败'
    error.value = msg
    ElMessage.error(msg)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-card">
      <h1 class="auth-title">注册学生账号</h1>
      <form @submit.prevent="handleSubmit">
        <label class="field">
          <span>用户名</span>
          <input v-model="form.username" type="text" autocomplete="username" />
        </label>
        <label class="field">
          <span>邮箱</span>
          <input v-model="form.email" type="email" autocomplete="email" />
        </label>
        <label class="field">
          <span>密码（至少 8 位，含字母与数字）</span>
          <input v-model="form.password" type="password" autocomplete="new-password" />
        </label>
        <label class="field">
          <span>确认密码</span>
          <input v-model="form.confirm" type="password" autocomplete="new-password" />
        </label>
        <p v-if="error" class="form-error">{{ error }}</p>
        <button class="primary-btn" type="submit" :disabled="submitting">
          {{ submitting ? '提交中…' : '注册' }}
        </button>
      </form>
      <p class="hint">已有账号？<router-link to="/login">返回登录</router-link></p>
      <p class="hint">注册默认为学生；成为教师需登录后提交教师申请。</p>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  background: #1e3a5f;
}
.auth-card {
  width: 380px;
  padding: 32px;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
}
.auth-title {
  margin: 0 0 20px;
  font-size: 20px;
  text-align: center;
}
.field {
  display: block;
  margin-bottom: 14px;
  color: #374151;
  font-size: 13px;
}
.field span {
  display: block;
  margin-bottom: 6px;
}
.field input {
  width: 100%;
  padding: 9px 11px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 14px;
}
.primary-btn {
  width: 100%;
  padding: 10px 0;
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
.form-error {
  margin: 0 0 10px;
  color: #dc2626;
  font-size: 13px;
}
.hint {
  margin: 12px 0 0;
  text-align: center;
  font-size: 13px;
  color: #64748b;
}
</style>
