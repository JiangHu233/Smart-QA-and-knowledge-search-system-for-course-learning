<script setup lang="ts">
/**
 * 学生检索明细（M3）。FR-22；API-17；BR-12；TC-10/TC-16。
 * 仅课程教师/助教与管理员可见（后端校验，学生调用返回 403）。
 * 本页只展示检索日志，不提供资料内容或下载入口。
 */
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import { errorText, fetchSearchLogs } from "@/api/stats";
import type { SearchLogItem, StatsDateParams } from "@/api/stats";
import { useAuthStore } from "@/stores/auth";

import StatsRangePicker from "./components/StatsRangePicker.vue";

const PAGE_SIZES = [20, 50, 100];

const route = useRoute();
const auth = useAuthStore();

const courseId = computed(() => Number(route.params.courseId));
const isAdmin = computed(() => auth.user?.platform_role === "admin");

const params = ref<StatsDateParams>({});
const timezone = ref("Asia/Shanghai");
const items = ref<SearchLogItem[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const loading = ref(false);
const error = ref("");

async function load(): Promise<void> {
  if (!Number.isInteger(courseId.value) || courseId.value <= 0) {
    error.value = "课程参数无效，请从课程列表重新进入";
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    const { data } = await fetchSearchLogs(courseId.value, { ...params.value, page: page.value, page_size: pageSize.value });
    items.value = data.items;
    total.value = data.total;
    // 当前页因数据变化而超出范围时（如翻页后切换日期），回到第一页重新加载。
    if (data.total > 0 && data.items.length === 0 && page.value > 1) {
      page.value = 1;
      await load();
    }
  } catch (cause) {
    items.value = [];
    total.value = 0;
    error.value = errorText(cause, "检索明细加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

function onRangeChange(value: { start_date: string; end_date: string }): void {
  params.value = value;
  page.value = 1;
  void load();
}

function goToPage(next: number): void {
  const last = Math.max(1, Math.ceil(total.value / pageSize.value));
  if (next < 1 || next > last || next === page.value) return;
  page.value = next;
  void load();
}

function changePageSize(event: Event): void {
  pageSize.value = Number((event.target as HTMLSelectElement).value);
  page.value = 1;
  void load();
}

const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)));

/** 后端时间为 UTC；按 Asia/Shanghai（APP_TIMEZONE）显示。 */
function formatTime(value: string): string {
  const date = new Date(value.endsWith("Z") ? value : `${value}Z`);
  return new Intl.DateTimeFormat("zh-CN", { timeZone: timezone.value, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).format(date);
}

onMounted(() => void load());
</script>

<template>
  <main class="logs">
    <header class="logs__header">
      <div>
        <h1 class="logs__title">学生检索明细</h1>
        <p class="logs__subtitle">仅包含课程在读学生的检索记录，按检索时间倒序排列</p>
      </div>
      <StatsRangePicker :disabled="loading" @change="onRangeChange" />
    </header>

    <p v-if="isAdmin" class="logs__notice">你以管理员身份查看该课程的学生检索明细。管理员可以查看全部课程的明细，但不能访问课程资料内容、下载与课程内检索。</p>
    <p v-if="error" class="logs__error" role="alert">{{ error }}</p>
    <p v-else-if="loading" class="logs__state">正在加载…</p>

    <section class="logs__body" aria-label="学生检索明细">
      <table v-if="items.length" class="table">
        <thead>
          <tr>
            <th>检索时间</th>
            <th>学生</th>
            <th>检索词</th>
            <th class="table__number">结果数</th>
            <th class="table__number">耗时</th>
            <th>是否零结果</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in items" :key="item.id">
            <td class="table__nowrap">{{ formatTime(item.created_at) }}</td>
            <td>{{ item.username }}</td>
            <td class="table__query">{{ item.query_text }}</td>
            <td class="table__number">{{ item.result_count }}</td>
            <td class="table__number">{{ item.latency_ms }} ms</td>
            <td>
              <span class="tag" :class="item.is_zero_result ? 'tag--warning' : 'tag--ok'">{{ item.is_zero_result ? "是" : "否" }}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else-if="!loading && !error" class="logs__state">所选日期范围内暂无学生检索记录</p>

      <nav v-if="total > 0" class="pager" aria-label="分页">
        <span class="pager__total">共 {{ total }} 条</span>
        <button type="button" :disabled="loading || page <= 1" @click="goToPage(page - 1)">上一页</button>
        <span>第 {{ page }} / {{ pageCount }} 页</span>
        <button type="button" :disabled="loading || page >= pageCount" @click="goToPage(page + 1)">下一页</button>
        <label class="pager__size">
          每页
          <select :value="pageSize" :disabled="loading" @change="changePageSize">
            <option v-for="size in PAGE_SIZES" :key="size" :value="size">{{ size }}</option>
          </select>
          条
        </label>
      </nav>
    </section>

    <RouterLink class="logs__back" :to="`/courses/${courseId}/stats`">返回学习看板</RouterLink>
  </main>
</template>

<style scoped>
.logs {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 1280px;
  margin: 0 auto;
  padding: 24px;
}

.logs__header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}

.logs__title {
  margin: 0;
  font-size: 22px;
  font-weight: 600;
  color: #1f1f1f;
}

.logs__subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: #8c8c8c;
}

.logs__notice,
.logs__state {
  margin: 0;
  padding: 10px 12px;
  border-radius: 6px;
  background: #fff7e6;
  color: #ad4e00;
  font-size: 14px;
}

.logs__state {
  background: #f5f5f5;
  color: #595959;
  text-align: center;
}

.logs__error {
  margin: 0;
  padding: 10px 12px;
  border-radius: 6px;
  background: #fff1f0;
  color: #cf1322;
  font-size: 14px;
}

.logs__body {
  padding: 20px;
  border: 1px solid #f0f0f0;
  border-radius: 8px;
  background: #fff;
}

.table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.table th,
.table td {
  padding: 10px 12px;
  border-bottom: 1px solid #f0f0f0;
  text-align: left;
}

.table th {
  background: #fafafa;
  color: #595959;
  font-weight: 500;
  white-space: nowrap;
}

.table__number {
  text-align: right;
}

.table__nowrap {
  white-space: nowrap;
}

.table__query {
  max-width: 520px;
  overflow-wrap: anywhere;
}

.tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 12px;
}

.tag--warning {
  background: #fff7e6;
  color: #ad4e00;
}

.tag--ok {
  background: #f6ffed;
  color: #389e0d;
}

.pager {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  font-size: 14px;
  color: #595959;
}

.pager__total {
  margin-right: auto;
}

.pager button,
.pager select {
  padding: 4px 10px;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  background: #fff;
  font-size: 14px;
  cursor: pointer;
}

.pager button:disabled {
  color: #bfbfbf;
  cursor: not-allowed;
}

.logs__back {
  font-size: 14px;
}
</style>
