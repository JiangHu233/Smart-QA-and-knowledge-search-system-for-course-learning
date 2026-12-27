// 与后端 Pydantic Schema 对齐的领域类型骨架（snake_case 沿用后端 JSON 字段）

export type PlatformRole = 'student' | 'teacher' | 'assistant' | 'admin'
export type UserStatus = 'active' | 'disabled'
export type CourseRole = 'instructor' | 'assistant' | 'student'
export type EffectiveInviteStatus = 'active' | 'disabled' | 'expired'
export type MaterialStatus = 'processing' | 'available' | 'failed' | 'offlined'
export type FileExt = 'pdf' | 'docx' | 'txt' | 'md'

export interface User {
  id: number
  username: string
  email: string
  role: PlatformRole
  status: UserStatus
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in_minutes: number
  user: User
}

export interface TeacherApplication {
  id: number
  user_id: number
  reason: string | null
  status: 'pending' | 'approved' | 'rejected'
  reviewer_id: number | null
  reviewed_at: string | null
  created_at: string
}

export interface Course {
  id: number
  name: string
  code: string
  description: string | null
  owner_id: number
  created_at: string
  updated_at: string
  my_course_role?: CourseRole | null
}

export interface InviteCode {
  id: number
  course_id: number
  code: string
  target_role: 'student' | 'assistant'
  status: EffectiveInviteStatus
  expires_at: string
  used_count: number
  created_by: number
  created_at: string
}

export interface JoinCourseResponse {
  course_id: number
  course_name: string
  course_role: CourseRole
  status: 'active'
  already_member: boolean
}

export interface Member {
  user_id: number
  username: string
  course_role: CourseRole
  status: 'active' | 'left'
  joined_at: string
  left_at: string | null
}

export interface Material {
  id: number
  course_id: number
  title: string
  description: string | null
  original_filename: string
  file_ext: FileExt
  size_bytes: number
  uploaded_by: number
  status: MaterialStatus
  error_message: string | null
  parse_started_at: string | null
  indexed_at: string | null
  page_count: number | null
  created_at: string
  updated_at: string
}

export interface SearchResultItem {
  material_id: number
  material_title: string
  file_ext: FileExt
  segment_id: number
  kind: 'title' | 'body'
  page_no: number | null
  snippet_html: string
  score: number
  created_at: string
}

export interface SearchResponse {
  items: SearchResultItem[]
  total: number
  page: number
  page_size: number
  query: string
  degraded_to_or: boolean
  message: string | null
}

export interface QaCitation {
  material_id: number
  material_title: string
  file_ext: FileExt
  segment_id: number
  page_no: number | null
  excerpt: string
  score: number
  created_at: string
}

export interface QaResponse {
  question: string
  answer: string
  answered: boolean
  citations: QaCitation[]
  message: string | null
}

/** 多轮问答：前端会话携带的历史消息（后端不落库，按 LLM_MAX_HISTORY_MESSAGES 截断） */
export interface QaHistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

/** 本人问答历史条目（ADR-12） */
export interface QaHistoryItem {
  id: number
  course_id: number
  question: string
  answer: string
  answered: boolean
  citations: QaCitation[]
  stream: boolean
  created_at: string
}

export interface SearchHistoryItem {
  id: number
  course_id: number
  query_text: string
  filters_json: string
  result_count: number
  is_zero_result: boolean
  created_at: string
}

export interface SearchLogItem {
  id: number
  course_id: number
  user_id: number
  username: string
  query_text: string
  filters_json: string
  result_count: number
  latency_ms: number
  is_zero_result: boolean
  created_at: string
}

export interface StatsRange {
  start_date: string
  end_date: string
  timezone: string
}

export interface MaterialStats {
  range: StatsRange
  total_count: number
  by_status: Record<string, number>
  by_type: Record<string, number>
  total_size_bytes: number
  view_count: number
  download_count: number
  recent_uploads: Material[]
}

export interface KeywordCount {
  query: string
  count: number
}

export interface DailyCount {
  date: string
  count: number
}

export interface SearchStats {
  range: StatsRange
  top_n: number
  top_queries: KeywordCount[]
  zero_result_queries: KeywordCount[]
  daily_search_counts: DailyCount[]
}

export interface ActivityStats {
  range: StatsRange
  active_student_count: number
  student_search_count: number
  avg_searches_per_student: number
  daily_active_students: DailyCount[]
}

export interface PageResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface PageQuery {
  page?: number
  page_size?: number
}

export interface ApiErrorBody {
  code: string
  message: string
  details?: Record<string, unknown>
}
