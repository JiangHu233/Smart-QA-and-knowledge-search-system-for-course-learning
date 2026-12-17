import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as authApi from '@/api/auth'
import type { User } from '@/types/api'
import { tokenStorage } from '@/utils/token'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const token = ref<string | null>(tokenStorage.get())
  const loading = ref(false)

  const isAuthenticated = computed(() => Boolean(token.value && user.value))

  async function login(payload: authApi.LoginPayload): Promise<void> {
    loading.value = true
    try {
      const result = await authApi.login(payload)
      tokenStorage.set(result.access_token)
      token.value = result.access_token
      user.value = result.user
    } finally {
      loading.value = false
    }
  }

  async function fetchMe(): Promise<User | null> {
    if (!token.value) return null
    loading.value = true
    try {
      user.value = await authApi.getMe()
      return user.value
    } catch {
      logout()
      return null
    } finally {
      loading.value = false
    }
  }

  function logout(): void {
    tokenStorage.clear()
    token.value = null
    user.value = null
  }

  return { user, token, loading, isAuthenticated, login, fetchMe, logout }
})
