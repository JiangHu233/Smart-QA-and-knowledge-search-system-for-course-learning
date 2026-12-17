import http from './http'
import type {
  Course,
  CourseRole,
  InviteCode,
  JoinCourseResponse,
  Member,
  PageQuery,
  PageResponse,
} from '@/types/api'

export interface CoursePayload {
  name: string
  code: string
  description?: string | null
}

export function listCourses(params: PageQuery = {}): Promise<PageResponse<Course>> {
  return http.get<PageResponse<Course>>('/courses', { params }).then((res) => res.data)
}

export function createCourse(payload: CoursePayload): Promise<Course> {
  return http.post<Course>('/courses', payload).then((res) => res.data)
}

export function getCourse(courseId: number): Promise<Course> {
  return http.get<Course>(`/courses/${courseId}`).then((res) => res.data)
}

export function updateCourse(
  courseId: number,
  payload: Partial<CoursePayload>,
): Promise<Course> {
  return http.patch<Course>(`/courses/${courseId}`, payload).then((res) => res.data)
}

export function joinCourse(code: string): Promise<JoinCourseResponse> {
  return http.post<JoinCourseResponse>('/courses/join', { code }).then((res) => res.data)
}

export function listInviteCodes(courseId: number): Promise<InviteCode[]> {
  return http
    .get<InviteCode[]>(`/courses/${courseId}/invite-codes`)
    .then((res) => res.data)
}

export function createInviteCode(
  courseId: number,
  targetRole: 'student' | 'assistant',
): Promise<InviteCode> {
  return http
    .post<InviteCode>(`/courses/${courseId}/invite-codes`, { target_role: targetRole })
    .then((res) => res.data)
}

export function disableInviteCode(courseId: number, codeId: number): Promise<InviteCode> {
  return http
    .post<InviteCode>(`/courses/${courseId}/invite-codes/${codeId}/disable`)
    .then((res) => res.data)
}

export function resetInviteCode(courseId: number, codeId: number): Promise<InviteCode> {
  return http
    .post<InviteCode>(`/courses/${courseId}/invite-codes/${codeId}/reset`)
    .then((res) => res.data)
}

export function listMembers(
  courseId: number,
  params: PageQuery = {},
): Promise<PageResponse<Member>> {
  return http
    .get<PageResponse<Member>>(`/courses/${courseId}/members`, { params })
    .then((res) => res.data)
}

export function addMember(
  courseId: number,
  payload: { user_id: number; course_role: Exclude<CourseRole, 'instructor'> },
): Promise<Member> {
  return http.post<Member>(`/courses/${courseId}/members`, payload).then((res) => res.data)
}

export function removeMember(courseId: number, userId: number): Promise<void> {
  return http.delete(`/courses/${courseId}/members/${userId}`).then(() => undefined)
}

export function leaveCourse(courseId: number): Promise<void> {
  return http.post(`/courses/${courseId}/leave`).then(() => undefined)
}
