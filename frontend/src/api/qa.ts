import http from './http'
import type { QaResponse } from '@/types/api'

/**
 * 课程内智能问答（RAG：后端用 FTS5 召回本课程资料片段，再调用外部 LLM 生成带出处回答）。
 * LLM 生成耗时较长，这里单独放宽超时。
 */
export function askCourse(courseId: number, question: string): Promise<QaResponse> {
  return http
    .post<QaResponse>(
      `/courses/${courseId}/qa`,
      { question },
      { timeout: 60000 },
    )
    .then((res) => res.data)
}
