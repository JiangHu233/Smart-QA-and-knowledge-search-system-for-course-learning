/**
 * 模块三（M3）统计接口封装。API-17～API-20。
 *
 * 【ADAPT】
 * - `@/api/http` 为共享 Axios 实例（JWT 注入与统一错误已在其中处理）；若骨架导出的是具名实例，请改这一行导入。
 * - 下列类型与后端 app/schemas/stats.py、app/schemas/search.py::SearchLogItem 一一对应。
 *   types/api.ts 为共享冻结文件，暂定义在本文件；如需迁入共享类型文件，由组长统一处理。
 */
import http from "@/api/http";

export interface StatsRange {
  start_date: string;
  end_date: string;
  timezone: string;
}

export interface RecentUpload {
  id: number;
  title: string;
  file_ext: string;
  size_bytes: number;
  status: string;
  created_at: string;
}

export interface MaterialStats {
  course_id: number;
  range: StatsRange;
  total_count: number;
  status_counts: Record<string, number>;
  file_type_counts: Record<string, number>;
  total_size_bytes: number;
  view_count: number;
  download_count: number;
  recent_uploads: RecentUpload[];
}

export interface QueryCount {
  query_text: string;
  count: number;
}

export interface DailyCount {
  date: string;
  count: number;
}

export interface SearchStats {
  course_id: number;
  range: StatsRange;
  total_search_count: number;
  top_queries: QueryCount[];
  zero_result_queries: QueryCount[];
  daily_search_counts: DailyCount[];
}

export interface ActivityStats {
  course_id: number;
  range: StatsRange;
  active_student_count: number;
  student_search_count: number;
  avg_searches_per_student: number;
  daily_active_students: DailyCount[];
}

/** 与 M2 的 SearchLogItem 对齐（app/schemas/search.py）。 */
export interface SearchLogItem {
  id: number;
  course_id: number;
  user_id: number;
  username: string;
  query_text: string;
  filters_json: string | null;
  result_count: number;
  latency_ms: number;
  is_zero_result: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface StatsDateParams {
  /** YYYY-MM-DD；不传表示默认最近 30 天（含今天）。 */
  start_date?: string;
  end_date?: string;
}

/** 日期范围的固定口径，与后端 DEFAULT_STATS_DAYS / MAX_STATS_DAYS 保持一致。 */
export const DEFAULT_STATS_DAYS = 30;
export const MAX_STATS_DAYS = 90;

const statsPath = (courseId: number) => `/courses/${courseId}/stats`;

/** 资料统计（API-18）。 */
export const fetchMaterialStats = (courseId: number, params: StatsDateParams = {}, recentLimit = 5) =>
  http.get<MaterialStats>(`${statsPath(courseId)}/materials`, { params: { ...params, recent_limit: recentLimit } });

/** 检索统计（API-19）。 */
export const fetchSearchStats = (courseId: number, params: StatsDateParams = {}, topN = 10) =>
  http.get<SearchStats>(`${statsPath(courseId)}/searches`, { params: { ...params, top_n: topN } });

/** 学习活跃度（API-20）。 */
export const fetchActivityStats = (courseId: number, params: StatsDateParams = {}) =>
  http.get<ActivityStats>(`${statsPath(courseId)}/activity`, { params });

/** 学生检索明细（API-17）。 */
export const fetchSearchLogs = (
  courseId: number,
  params: StatsDateParams & { page?: number; page_size?: number } = {},
) => http.get<Page<SearchLogItem>>(`${statsPath(courseId)}/search-logs`, { params });

export const errorText = (error: unknown, fallback: string): string => {
  const response = (error as { response?: { data?: { message?: unknown } } } | null)?.response;
  const message = (error as { message?: unknown } | null)?.message;
  const text = typeof response?.data?.message === "string" ? response.data.message : typeof message === "string" ? message : "";
  return text || fallback;
};
