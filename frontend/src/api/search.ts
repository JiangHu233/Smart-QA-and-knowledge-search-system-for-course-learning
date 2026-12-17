import http from './http'
import type {
  FileExt,
  PageQuery,
  PageResponse,
  SearchHistoryItem,
  SearchResponse,
} from '@/types/api'

export interface SearchParams extends PageQuery {
  q: string
  type?: FileExt
}

export function searchCourse(courseId: number, params: SearchParams): Promise<SearchResponse> {
  return http
    .get<SearchResponse>(`/courses/${courseId}/search`, { params })
    .then((res) => res.data)
}

export function getMySearchHistory(
  params: PageQuery = {},
): Promise<PageResponse<SearchHistoryItem>> {
  return http
    .get<PageResponse<SearchHistoryItem>>('/me/search-history', { params })
    .then((res) => res.data)
}
