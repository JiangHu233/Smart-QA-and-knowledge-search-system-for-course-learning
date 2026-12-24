<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { searchCourse } from '@/api/search'
import type { FileExt, SearchResultItem } from '@/types/api'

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
</style>
