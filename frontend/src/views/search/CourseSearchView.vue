<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ChatDotRound, Search } from '@element-plus/icons-vue'
import { searchCourse } from '@/api/search'
import { fetchMyQaHistory, streamCourseQa } from '@/api/qa'
import { renderMarkdown } from '@/utils/markdown'
import type {
  FileExt,
  QaCitation,
  QaHistoryItem,
  QaHistoryMessage,
  SearchResultItem,
} from '@/types/api'

const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.id)

const keyword = ref('')
const fileType = ref<FileExt | ''>('')
const searching = ref(false)
const searched = ref(false)
const error = ref('')
const items = ref<SearchResultItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const degradedToOr = ref(false)
const message = ref<string | null>(null)

// 智能问答抽屉（FTS5 召回本课程资料 + 外部 LLM 流式生成，SSE 多轮对话）
interface QaChatMessage {
  role: 'user' | 'assistant'
  content: string
  answered?: boolean
  message?: string | null
  citations?: QaCitation[]
  streaming?: boolean
  error?: string
}

const qaVisible = ref(false)
const qaInput = ref('')
const qaSending = ref(false)
const qaChat = ref<QaChatMessage[]>([])
const chatBox = ref<HTMLElement | null>(null)

// 问答历史（ADR-12）：本人最近问答，抽屉内切换查看
const qaHistoryVisible = ref(false)
const qaHistoryItems = ref<QaHistoryItem[]>([])
const qaHistoryTotal = ref(0)
const qaHistoryPage = ref(1)
const qaHistoryLoading = ref(false)

const typeLabels: Record<FileExt, string> = {
  pdf: 'PDF',
  docx: 'DOCX',
  txt: 'TXT',
  md: 'Markdown',
}

async function runSearch(nextPage = 1): Promise<void> {
  const query = keyword.value.trim()
  if (!query) {
    ElMessage.warning('请输入检索关键词')
    return
  }
  if (query.length > 200) {
    ElMessage.warning('关键词不能超过 200 个字符')
    return
  }

  searching.value = true
  error.value = ''
  page.value = nextPage
  try {
    const response = await searchCourse(courseId, {
      q: query,
      type: fileType.value || undefined,
      page: nextPage,
      page_size: pageSize.value,
    })
    items.value = response.items
    total.value = response.total
    degradedToOr.value = response.degraded_to_or
    message.value = response.message
    searched.value = true
  } catch (err) {
    error.value = err instanceof Error ? err.message : '检索失败'
  } finally {
    searching.value = false
  }
}

function handlePageChange(nextPage: number): void {
  void runSearch(nextPage)
}

function openQa(): void {
  if (!qaInput.value.trim() && keyword.value.trim()) {
    qaInput.value = keyword.value.trim()
  }
  qaVisible.value = true
  void scrollToBottom()
}

async function scrollToBottom(): Promise<void> {
  await nextTick()
  const el = chatBox.value
  if (el) {
    el.scrollTop = el.scrollHeight
  }
}

function clearQaChat(): void {
  if (qaSending.value) return
  qaChat.value = []
}

// 中文输入法选字确认的 Enter 不触发发送（isComposing）
function onQaKeydown(e: KeyboardEvent): void {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    void sendQa()
  }
}

async function loadQaHistory(page = 1): Promise<void> {
  qaHistoryLoading.value = true
  try {
    const response = await fetchMyQaHistory(page, 10)
    qaHistoryItems.value = response.items
    qaHistoryTotal.value = response.total
    qaHistoryPage.value = page
    qaHistoryVisible.value = true
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '加载问答历史失败')
  } finally {
    qaHistoryLoading.value = false
  }
}

function handleQaHistoryPageChange(page: number): void {
  void loadQaHistory(page)
}

async function sendQa(): Promise<void> {
  const question = qaInput.value.trim()
  if (!question) {
    ElMessage.warning('请输入问题')
    return
  }
  if (question.length > 200) {
    ElMessage.warning('问题不能超过 200 个字符')
    return
  }
  if (qaSending.value) return

  qaSending.value = true
  qaChat.value.push({ role: 'user', content: question })
  const reply: QaChatMessage = {
    role: 'assistant',
    content: '',
    answered: false,
    streaming: true,
  }
  qaChat.value.push(reply)
  qaInput.value = ''
  void scrollToBottom()

  // 历史为本次提问之前的完整轮次（不含刚压入的用户消息与占位回复），最多带 8 条
  const history: QaHistoryMessage[] = qaChat.value
    .slice(0, -2)
    .filter((m) => m.content.trim() && !m.error)
    .map((m) => ({ role: m.role, content: m.content }))
    .slice(-8)

  try {
    await streamCourseQa(courseId, question, history, {
      onMeta(meta) {
        reply.answered = meta.answered
        reply.citations = meta.citations
        reply.message = meta.message
        void scrollToBottom()
      },
      onDelta(content) {
        reply.content += content
        void scrollToBottom()
      },
      onError(code, msg) {
        reply.error = msg || '智能问答失败'
      },
      onDone() {
        reply.streaming = false
        void scrollToBottom()
      },
    })
  } finally {
    reply.streaming = false
    qaSending.value = false
    void scrollToBottom()
  }
}

function locateLabel(item: SearchResultItem): string {
  if (item.kind === 'title') return '标题命中'
  return item.page_no ? `第 ${item.page_no} 页片段` : '正文片段'
}
</script>

<template>
  <div class="page">
    <h1 class="page-title">课程内检索</h1>

    <div class="search-bar">
      <el-input
        v-model="keyword"
        placeholder="输入关键词，最多 200 字符；多个关键词需同时命中，无结果时自动按任一关键词匹配"
        maxlength="200"
        show-word-limit
        clearable
        class="search-input"
        @keyup.enter="runSearch(1)"
      />
      <el-select v-model="fileType" placeholder="类型" clearable class="type-select">
        <el-option label="PDF" value="pdf" />
        <el-option label="DOCX" value="docx" />
        <el-option label="TXT" value="txt" />
        <el-option label="Markdown" value="md" />
      </el-select>
      <el-button type="primary" :icon="Search" :loading="searching" @click="runSearch(1)">检索</el-button>
      <el-button type="success" :icon="ChatDotRound" @click="openQa">智能问答</el-button>
    </div>

    <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon class="result-alert" />
    <el-alert
      v-if="searched && degradedToOr && total > 0"
      type="warning"
      title="未找到同时包含全部关键词的资料，已按任一关键词匹配显示"
      :closable="false"
      show-icon
      class="result-alert"
    />

    <div v-if="searched && total > 0" class="result-meta">共 {{ total }} 条结果</div>

    <div v-if="total > 0" class="result-list">
      <el-card v-for="item in items" :key="item.segment_id" class="result-card" shadow="hover">
        <div class="result-head">
          <el-link type="primary" class="result-title" @click="router.push(`/materials/${item.material_id}`)">
            {{ item.material_title }}
          </el-link>
          <el-tag size="small">{{ typeLabels[item.file_ext] }}</el-tag>
          <el-tag size="small" type="info">{{ locateLabel(item) }}</el-tag>
          <span class="muted">上传于 {{ new Date(item.created_at).toLocaleDateString() }}</span>
        </div>
        <!-- snippet_html 由后端转义并仅包含 <mark> 标签，此处 v-html 安全（TC-12） -->
        <p class="snippet" v-html="item.snippet_html" />
      </el-card>
    </div>

    <el-empty
      v-else-if="searched && !searching"
      :description="message || '没有找到相关资料，请尝试其他关键词'"
    />

    <div v-if="total > pageSize" class="pagination-bar">
      <el-pagination
        layout="total, prev, pager, next"
        :total="total"
        :current-page="page"
        :page-size="pageSize"
        @current-change="handlePageChange"
      />
    </div>

    <el-drawer v-model="qaVisible" title="智能问答（基于本课程资料）" size="560px">
      <div class="qa-chat-wrap">
        <div v-if="qaHistoryVisible" class="qa-history">
          <div class="qa-history-head">
            <span class="qa-citations-title">我的问答历史（共 {{ qaHistoryTotal }} 条）</span>
            <el-button size="small" @click="qaHistoryVisible = false">返回对话</el-button>
          </div>
          <div v-loading="qaHistoryLoading" class="qa-history-list">
            <el-empty v-if="!qaHistoryLoading && !qaHistoryItems.length" description="还没有问答记录" />
            <el-card v-for="item in qaHistoryItems" :key="item.id" class="qa-citation" shadow="never">
              <div class="qa-citation-head">
                <el-tag v-if="item.answered" size="small" type="success">已回答</el-tag>
                <el-tag v-else size="small" type="info">未命中</el-tag>
                <span class="muted">{{ new Date(item.created_at).toLocaleString() }}</span>
              </div>
              <p class="qa-history-question">{{ item.question }}</p>
              <div v-if="item.answer" class="qa-md qa-md-history" v-html="renderMarkdown(item.answer)"></div>
              <p v-else-if="item.citations.length === 0" class="qa-citation-excerpt">当前课程资料中未找到相关内容</p>
            </el-card>
          </div>
          <div v-if="qaHistoryTotal > 10" class="pagination-bar qa-history-pager">
            <el-pagination
              layout="total, prev, pager, next"
              :total="qaHistoryTotal"
              :current-page="qaHistoryPage"
              :page-size="10"
              @current-change="handleQaHistoryPageChange"
            />
          </div>
        </div>
        <template v-else>
        <div ref="chatBox" class="qa-chat">
          <div v-if="!qaChat.length" class="qa-hint">
            输入问题，系统会从本课程资料中检索相关内容并生成带出处的回答（回答可能不完美，请以引用原文为准）。支持连续追问。
          </div>
          <template v-for="(msg, idx) in qaChat" :key="idx">
            <div v-if="msg.role === 'user'" class="qa-row qa-row-user">
              <div class="qa-bubble qa-bubble-user">{{ msg.content }}</div>
            </div>
            <div v-else class="qa-row qa-row-bot">
              <div class="qa-bubble qa-bubble-bot">
                <span v-if="msg.streaming && !msg.content" class="qa-thinking">正在检索课程资料…</span>
                <template v-else-if="msg.content">
                  <!-- LLM 输出的 Markdown；renderMarkdown 内部经 DOMPurify 消毒，v-html 安全 -->
                  <div class="qa-md" v-html="renderMarkdown(msg.content)"></div>
                  <span v-if="msg.streaming" class="qa-cursor">▍</span>
                </template>
              </div>
              <el-alert
                v-if="msg.error"
                type="error"
                :title="msg.error"
                :closable="false"
                show-icon
                class="qa-alert"
              />
              <el-alert
                v-else-if="!msg.streaming && !msg.answered && msg.message"
                type="info"
                :title="msg.message"
                :closable="false"
                show-icon
                class="qa-alert"
              />
              <div v-if="msg.citations?.length && !msg.streaming" class="qa-citations">
                <div class="qa-citations-title">引用来源</div>
                <el-card
                  v-for="(citation, cIdx) in msg.citations"
                  :key="citation.segment_id"
                  class="qa-citation"
                  shadow="never"
                >
                  <div class="qa-citation-head">
                    <span class="qa-citation-index">[{{ cIdx + 1 }}]</span>
                    <el-link type="primary" @click="router.push(`/materials/${citation.material_id}`)">
                      {{ citation.material_title }}
                    </el-link>
                    <el-tag size="small">{{ typeLabels[citation.file_ext] }}</el-tag>
                    <el-tag v-if="citation.page_no" size="small" type="info">
                      第 {{ citation.page_no }} 页
                    </el-tag>
                  </div>
                  <p class="qa-citation-excerpt">{{ citation.excerpt }}</p>
                </el-card>
              </div>
            </div>
          </template>
        </div>
        <div class="qa-input-bar">
          <el-input
            v-model="qaInput"
            type="textarea"
            :rows="2"
            maxlength="200"
            show-word-limit
            placeholder="例如：什么是监督学习？（Enter 发送，Shift+Enter 换行）"
            @keydown="onQaKeydown"
          />
          <div class="qa-input-actions">
            <el-button size="small" :disabled="qaSending" @click="clearQaChat">清空对话</el-button>
            <el-button size="small" @click="loadQaHistory(1)">历史记录</el-button>
            <el-button type="primary" :loading="qaSending" @click="sendQa">
              {{ qaSending ? '回答中…' : '提问' }}
            </el-button>
          </div>
        </div>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.search-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}

.search-input {
  flex: 1;
}

.type-select {
  width: 130px;
}

.result-alert {
  margin-bottom: 12px;
}

.result-meta {
  color: #64748b;
  font-size: 13px;
  margin-bottom: 12px;
}

.result-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.result-card {
  cursor: default;
}

.result-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.result-title {
  font-size: 15px;
  font-weight: 600;
}

.snippet {
  margin: 10px 0 0;
  line-height: 1.7;
  color: #334155;
  word-break: break-word;
}

.snippet :deep(mark) {
  background: #fde68a;
  padding: 0 2px;
  border-radius: 2px;
}

.muted {
  color: #94a3b8;
  font-size: 12px;
}

.pagination-bar {
  display: flex;
  justify-content: center;
  margin-top: 20px;
}

.qa-chat-wrap {
  display: flex;
  flex-direction: column;
  height: 100%;
  gap: 12px;
}

.qa-chat {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding-right: 4px;
}

.qa-hint {
  margin: 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.6;
  background: #f8fafc;
  border-radius: 8px;
  padding: 10px 12px;
}

.qa-row {
  display: flex;
  flex-direction: column;
}

.qa-row-user {
  align-items: flex-end;
}

.qa-row-bot {
  align-items: flex-start;
}

.qa-bubble {
  max-width: 88%;
  padding: 10px 14px;
  border-radius: 10px;
  line-height: 1.8;
  word-break: break-word;
  white-space: pre-wrap;
}

.qa-bubble-user {
  background: #409eff;
  color: #fff;
  border-bottom-right-radius: 2px;
}

.qa-bubble-bot {
  background: #f1f5f9;
  color: #1f2937;
  border-bottom-left-radius: 2px;
}

.qa-thinking {
  color: #94a3b8;
}

.qa-cursor {
  display: inline-block;
  animation: qa-blink 1s step-start infinite;
}

@keyframes qa-blink {
  50% {
    opacity: 0;
  }
}

/* Markdown 渲染（消毒后的 LLM 输出） */
.qa-md :deep(p) {
  margin: 0 0 6px;
}

.qa-md :deep(p:last-child) {
  margin-bottom: 0;
}

.qa-md :deep(ul),
.qa-md :deep(ol) {
  margin: 4px 0 6px;
  padding-left: 20px;
}

.qa-md :deep(li) {
  margin: 2px 0;
}

.qa-md :deep(h1),
.qa-md :deep(h2),
.qa-md :deep(h3),
.qa-md :deep(h4) {
  margin: 8px 0 4px;
  font-size: 14px;
  font-weight: 600;
}

.qa-md :deep(code) {
  background: #e2e8f0;
  border-radius: 3px;
  padding: 0 4px;
  font-size: 13px;
}

.qa-md :deep(pre) {
  background: #e2e8f0;
  border-radius: 6px;
  padding: 8px 10px;
  overflow-x: auto;
}

.qa-md :deep(pre code) {
  background: none;
  padding: 0;
}

.qa-md :deep(blockquote) {
  margin: 6px 0;
  padding: 2px 10px;
  border-left: 3px solid #cbd5e1;
  color: #475569;
}

.qa-md :deep(a) {
  color: #2563eb;
}

.qa-md :deep(table) {
  border-collapse: collapse;
  margin: 6px 0;
}

.qa-md :deep(th),
.qa-md :deep(td) {
  border: 1px solid #cbd5e1;
  padding: 3px 8px;
  font-size: 13px;
}

.qa-md-history {
  margin-top: 6px;
  font-size: 13px;
  line-height: 1.7;
  color: #475569;
  word-break: break-word;
}

.qa-alert {
  margin-top: 6px;
  width: 100%;
}

.qa-input-bar {
  border-top: 1px solid #e2e8f0;
  padding-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.qa-history {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
}

.qa-history-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.qa-history-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-right: 4px;
}

.qa-history-question {
  margin: 8px 0 0;
  font-weight: 600;
  color: #1f2937;
  word-break: break-word;
}

.qa-history-pager {
  margin-top: 0;
}

.qa-input-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.qa-citations {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}

.qa-citations-title {
  color: #475569;
  font-size: 13px;
  font-weight: 600;
}

.qa-citation-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.qa-citation-index {
  color: #475569;
  font-weight: 600;
}

.qa-citation-excerpt {
  margin: 8px 0 0;
  color: #475569;
  font-size: 13px;
  line-height: 1.6;
  word-break: break-word;
}
</style>
