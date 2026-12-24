<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { getMySearchHistory } from '@/api/search'
import type { SearchHistoryItem } from '@/types/api'

const loading = ref(false)
const error = ref('')
const items = ref<SearchHistoryItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)

async function loadHistory(nextPage = 1): Promise<void> {
  loading.value = true
  error.value = ''
  page.value = nextPage
  try {
    const response = await getMySearchHistory({ page: nextPage, page_size: pageSize.value })
    items.value = response.items
    total.value = response.total
  } catch (err) {
    error.value = err instanceof Error ? err.message : '检索历史加载失败'
  } finally {
    loading.value = false
  }
}

function handlePageChange(nextPage: number): void {
  void loadHistory(nextPage)
}

function formatTime(value: string): string {
  return new Date(value).toLocaleString()
}

onMounted(() => void loadHistory(1))
</script>

<template>
  <div class="page">
    <h1 class="page-title">我的检索历史</h1>

    <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon class="history-alert" />

    <el-table v-loading="loading" :data="items" class="history-table">
      <el-table-column label="检索词" min-width="260">
        <template #default="{ row }">{{ row.query_text }}</template>
      </el-table-column>
      <el-table-column label="结果数" width="110">
        <template #default="{ row }">
          <el-tag v-if="row.is_zero_result" type="info" size="small">无结果</el-tag>
          <span v-else>{{ row.result_count }}</span>
        </template>
      </el-table-column>
      <el-table-column label="课程" width="90">
        <template #default="{ row }"> #{{ row.course_id }} </template>
      </el-table-column>
      <el-table-column label="时间" width="180">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
      <template #empty>
        <el-empty description="暂无检索记录" />
      </template>
    </el-table>

    <div class="pagination-bar">
      <el-pagination
        layout="total, prev, pager, next, sizes"
        :total="total"
        :current-page="page"
        :page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        @current-change="handlePageChange"
        @size-change="(size: number) => { pageSize = size; void loadHistory(1) }"
      />
    </div>
  </div>
</template>

<style scoped>
.history-alert {
  margin-bottom: 12px;
}

.history-table {
  background: #fff;
}

.pagination-bar {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
