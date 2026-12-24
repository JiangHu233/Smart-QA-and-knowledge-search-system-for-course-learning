import http from './http'
import type {
  PageQuery,
  PageResponse,
  PlatformRole,
  TeacherApplication,
  User,
  UserStatus,
} from '@/types/api'

export function listTeacherApplications(
  params: PageQuery & { status?: 'pending' | 'approved' | 'rejected' } = {},
): Promise<PageResponse<TeacherApplication>> {
  return http
    .get<PageResponse<TeacherApplication>>('/admin/teacher-applications', { params })
    .then((res) => res.data)
}

export function reviewTeacherApplication(
  applicationId: number,
  decision: 'approve' | 'reject',
): Promise<TeacherApplication> {
  return http
    .post<TeacherApplication>(`/admin/teacher-applications/${applicationId}/${decision}`)
    .then((res) => res.data)
}

export function listUsers(params: PageQuery & { q?: string } = {}): Promise<PageResponse<User>> {
  return http.get<PageResponse<User>>('/admin/users', { params }).then((res) => res.data)
}

export interface AdminUserCreatePayload {
  username: string
  email: string
  password: string
  role: PlatformRole
}

export function createUser(payload: AdminUserCreatePayload): Promise<User> {
  return http.post<User>('/admin/users', payload).then((res) => res.data)
}

export function updateUser(
  userId: number,
  payload: { role?: PlatformRole; status?: UserStatus },
): Promise<User> {
  return http.patch<User>(`/admin/users/${userId}`, payload).then((res) => res.data)
}
