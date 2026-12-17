import http from './http'
import type {
  ActivityStats,
  MaterialStats,
  PageQuery,
  PageResponse,
  SearchLogItem,
  SearchStats,
} from '@/types/api'

export interface DateRangeParams {
  start_date?: string
  end_date?: string
}

export function listSearchLogs(
  courseId: number,
  params: PageQuery & DateRangeParams = {},
): Promise<PageResponse<SearchLogItem>> {
  return http
    .get<PageResponse<SearchLogItem>>(`/courses/${courseId}/search-logs`, { params })
    .then((res) => res.data)
}

export function getMaterialStats(
  courseId: number,
  params: DateRangeParams & { recent_limit?: number } = {},
): Promise<MaterialStats> {
  return http
    .get<MaterialStats>(`/courses/${courseId}/stats/materials`, { params })
    .then((res) => res.data)
}

export function getSearchStats(
  courseId: number,
  params: DateRangeParams & { top_n?: number } = {},
): Promise<SearchStats> {
  return http
    .get<SearchStats>(`/courses/${courseId}/stats/search`, { params })
    .then((res) => res.data)
}

export function getActivityStats(
  courseId: number,
  params: DateRangeParams = {},
): Promise<ActivityStats> {
  return http
    .get<ActivityStats>(`/courses/${courseId}/stats/activity`, { params })
    .then((res) => res.data)
}
