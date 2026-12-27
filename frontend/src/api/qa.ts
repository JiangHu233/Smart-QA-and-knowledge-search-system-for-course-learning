import http from './http'
import { tokenStorage } from '@/utils/token'
import type {
  PageResponse,
  QaCitation,
  QaHistoryItem,
  QaHistoryMessage,
  QaResponse,
} from '@/types/api'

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

/** 本人问答历史（ADR-12）：分页倒序，仅本人可见 */
export function fetchMyQaHistory(
  page = 1,
  pageSize = 10,
): Promise<PageResponse<QaHistoryItem>> {
  return http
    .get<PageResponse<QaHistoryItem>>('/me/qa-history', {
      params: { page, page_size: pageSize },
    })
    .then((res) => res.data)
}

export interface QaStreamMeta {
  question: string
  answered: boolean
  citations: QaCitation[]
  message: string | null
}

export interface QaStreamHandlers {
  onMeta: (meta: QaStreamMeta) => void
  onDelta: (content: string) => void
  onError: (code: string, message: string) => void
  onDone: () => void
}

/**
 * SSE 流式问答：POST /courses/:id/qa/stream。
 * 帧序列 meta（引用）→ delta*（回答增量）→ error? → done。
 * 用 fetch 而非 axios：需要逐块读取响应体；401 时与 http.ts 一致地清除令牌。
 */
export async function streamCourseQa(
  courseId: number,
  question: string,
  history: QaHistoryMessage[],
  handlers: QaStreamHandlers,
): Promise<void> {
  const base = import.meta.env.VITE_API_BASE_URL || '/api/v1'
  const token = tokenStorage.get()
  let response: Response
  try {
    response = await fetch(`${base}/courses/${courseId}/qa/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ question, history }),
    })
  } catch {
    handlers.onError('NETWORK_ERROR', '网络异常，请稍后重试')
    handlers.onDone()
    return
  }

  if (!response.ok || !response.body) {
    let code = 'NETWORK_ERROR'
    let message = '智能问答服务暂时不可用，请稍后重试'
    try {
      const body = (await response.json()) as { code?: string; message?: string }
      code = body.code || code
      message = body.message || message
    } catch {
      // 保留默认错误文案
    }
    if (response.status === 401) {
      tokenStorage.clear()
    }
    handlers.onError(code, message)
    handlers.onDone()
    return
  }

  let doneNotified = false
  const notifyDone = (): void => {
    if (!doneNotified) {
      doneNotified = true
      handlers.onDone()
    }
  }

  const dispatch = (frame: string): void => {
    let event = 'message'
    const dataLines: string[] = []
    for (const line of frame.split('\n')) {
      if (line.startsWith('event:')) {
        event = line.slice('event:'.length).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice('data:'.length).trim())
      }
    }
    if (!dataLines.length) {
      return
    }
    let payload: Record<string, unknown>
    try {
      payload = JSON.parse(dataLines.join('\n')) as Record<string, unknown>
    } catch {
      return
    }
    if (event === 'meta') {
      handlers.onMeta({
        question: String(payload.question ?? ''),
        answered: Boolean(payload.answered),
        citations: (payload.citations as QaCitation[]) || [],
        message: (payload.message as string | null) ?? null,
      })
    } else if (event === 'delta') {
      const content = payload.content
      if (typeof content === 'string' && content) {
        handlers.onDelta(content)
      }
    } else if (event === 'error') {
      handlers.onError(
        String(payload.code ?? 'QA_UPSTREAM_ERROR'),
        String(payload.message ?? '智能问答失败'),
      )
    } else if (event === 'done') {
      notifyDone()
    }
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (value) {
      buffer += decoder.decode(value, { stream: true })
      let idx = buffer.indexOf('\n\n')
      while (idx >= 0) {
        dispatch(buffer.slice(0, idx))
        buffer = buffer.slice(idx + 2)
        idx = buffer.indexOf('\n\n')
      }
    }
    if (done) {
      break
    }
  }
  if (buffer.trim()) {
    dispatch(buffer)
  }
  notifyDone()
}
