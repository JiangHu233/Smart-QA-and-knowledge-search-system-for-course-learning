// ADR-07：令牌存 sessionStorage，登出/401 时清除；权限始终以后端为准
const TOKEN_KEY = 'course_qa_access_token'

export const tokenStorage = {
  get(): string | null {
    return sessionStorage.getItem(TOKEN_KEY)
  },
  set(token: string): void {
    sessionStorage.setItem(TOKEN_KEY, token)
  },
  clear(): void {
    sessionStorage.removeItem(TOKEN_KEY)
  },
}
