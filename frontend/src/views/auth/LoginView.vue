<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const form = reactive({ account: '', password: '' })
const error = ref('')
const submitting = ref(false)

async function handleSubmit(): Promise<void> {
  if (!form.account.trim() || !form.password) {
    error.value = '请输入账号和密码'
    return
  }
  error.value = ''
  submitting.value = true
  try {
    await auth.login({ account: form.account.trim(), password: form.password })
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/courses'
    router.push(redirect)
  } catch (err) {
    const message = err instanceof Error ? err.message : '登录失败'
    error.value = message
    ElMessage.error(message)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-card">
      <h1 class="auth-title">课程资料检索与学习看板</h1>
      <form @submit.prevent="handleSubmit">
        <label class="field">
          <span>账号（用户名或邮箱）</span>
          <input v-model="form.account" type="text" autocomplete="username" />
        </label>
        <label class="field">
          <span>密码</span>
          <input v-model="form.password" type="password" autocomplete="current-password" />
        </label>
        <p v-if="error" class="form-error">{{ error }}</p>
        <button class="primary-btn" type="submit" :disabled="submitting">
          {{ submitting ? '登录中…' : '登录' }}
        </button>
      </form>
      <p class="hint">
        还没有账号？<router-link to="/register">立即注册</router-link>
      </p>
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
  width: 360px;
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
  margin: 16px 0 0;
  text-align: center;
  font-size: 13px;
}
</style>
