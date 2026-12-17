import http from './http'
import type { TeacherApplication, TokenResponse, User } from '@/types/api'

export interface RegisterPayload {
  username: string
  email: string
  password: string
}

export interface LoginPayload {
  account: string
  password: string
}

export function register(payload: RegisterPayload): Promise<User> {
  return http.post<User>('/auth/register', payload).then((res) => res.data)
}

export function login(payload: LoginPayload): Promise<TokenResponse> {
  return http.post<TokenResponse>('/auth/login', payload).then((res) => res.data)
}

export function getMe(): Promise<User> {
  return http.get<User>('/auth/me').then((res) => res.data)
}

export function submitTeacherApplication(reason?: string): Promise<TeacherApplication> {
  return http
    .post<TeacherApplication>('/teacher-applications', { reason: reason ?? null })
    .then((res) => res.data)
}
