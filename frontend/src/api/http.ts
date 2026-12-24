import axios, { AxiosError } from 'axios'
import type { ApiErrorBody } from '@/types/api'
import { tokenStorage } from '@/utils/token'

export class ApiClientError extends Error {
  code: string
  status: number
  details: Record<string, unknown>

  constructor(code: string, message: string, status: number, details: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiClientError'
    this.code = code
    this.status = status
    this.details = details
  }
}

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 30000,
})

http.interceptors.request.use((config) => {
  const token = tokenStorage.get()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const status = error.response?.status ?? 0
    const body = error.response?.data
    if (status === 401) {
      tokenStorage.clear()
    }
    const message = body?.message || error.message || '请求失败，请稍后重试'
    return Promise.reject(
      new ApiClientError(body?.code || 'NETWORK_ERROR', message, status, body?.details || {}),
    )
  },
)

export default http
