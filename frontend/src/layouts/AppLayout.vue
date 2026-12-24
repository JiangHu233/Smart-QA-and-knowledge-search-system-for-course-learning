<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const isAdmin = computed(() => auth.user?.role === 'admin')
const isStudent = computed(() => auth.user?.role === 'student')

function handleLogout(): void {
  auth.logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <div class="layout">
    <header class="topbar">
      <div class="brand">课程资料检索与学习看板</div>
      <nav class="nav">
        <router-link to="/courses">我的课程</router-link>
        <router-link to="/me/search-history">检索历史</router-link>
        <router-link v-if="isStudent" to="/teacher-apply">教师申请</router-link>
        <router-link v-if="isAdmin" to="/admin/teacher-applications">教师审核</router-link>
        <router-link v-if="isAdmin" to="/admin/users">用户管理</router-link>
      </nav>
      <div class="account">
        <span v-if="auth.user">{{ auth.user.username }}（ID: {{ auth.user.id }} · {{ auth.user.role }}）</span>
        <button type="button" @click="handleLogout">退出</button>
      </div>
    </header>
    <main class="content">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.layout {
  min-height: 100vh;
}

.topbar {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 12px 24px;
  color: #fff;
  background: #1e3a5f;
}

.brand {
  font-weight: 600;
}

.nav {
  display: flex;
  gap: 16px;
  flex: 1;
}

.nav a {
  color: #dbeafe;
  text-decoration: none;
}

.nav a.router-link-active {
  color: #fff;
  font-weight: 600;
}

.account {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.account button {
  padding: 4px 10px;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
}

.content {
  max-width: 1360px;
  margin: 0 auto;
}
</style>
