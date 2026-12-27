import { marked } from 'marked'
import DOMPurify from 'dompurify'

// LLM 回答按 Markdown 渲染；输出经 DOMPurify 消毒后才允许 v-html（防提示注入/XSS）
marked.setOptions({ gfm: true, breaks: true })

export function renderMarkdown(text: string): string {
  if (!text) return ''
  const html = marked.parse(text, { async: false })
  return DOMPurify.sanitize(html, {
    ALLOWED_TAGS: [
      'p', 'br', 'strong', 'em', 'b', 'i', 'del', 's',
      'ul', 'ol', 'li', 'blockquote', 'code', 'pre',
      'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr',
      'a', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
    ],
    ALLOWED_ATTR: ['href', 'title', 'target', 'rel'],
  })
}
