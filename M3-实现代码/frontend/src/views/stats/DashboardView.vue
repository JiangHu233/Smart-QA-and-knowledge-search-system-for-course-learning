<script setup lang="ts">
/**
 * 学习看板（M3）。FR-19～FR-21；API-18～API-20；TC-09/TC-10/TC-16。
 * 可见入口：课程教师/助教、管理员（管理员可看全部课程，但不能访问资料内容与课程检索）。
 */
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import { errorText, fetchActivityStats, fetchMaterialStats, fetchSearchStats } from "@/api/stats";
import type { ActivityStats, MaterialStats, SearchStats, StatsDateParams } from "@/api/stats";
import { useAuthStore } from "@/stores/auth";

import QueryBarChart from "./components/QueryBarChart.vue";
import StatsRangePicker from "./components/StatsRangePicker.vue";
import TrendChart from "./components/TrendChart.vue";

/** 资料状态的中文显示；未知状态原样显示。 */
const STATUS_LABELS: Record<string, string> = { ready: "已发布", processing: "处理中", failed: "解析失败", offlined: "已下架" };

const route = useRoute();
const auth = useAuthStore();

const courseId = computed(() => Number(route.params.courseId));
const isAdmin = computed(() => auth.user?.platform_role === "admin");

const params = ref<StatsDateParams>({});
const timezone = ref("Asia/Shanghai");
const loading = ref(true);
const material = ref<MaterialStats | null>(null);
const search = ref<SearchStats | null>(null);
const activity = ref<ActivityStats | null>(null);
const errors = ref<Record<"materials" | "searches" | "activity", string>>({ materials: "", searches: "", activity: "" });

async function load(): Promise<void> {
  if (!Number.isInteger(courseId.value) || courseId.value <= 0) {
    const message = "课程参数无效，请从课程列表重新进入看板";
    errors.value = { materials: message, searches: message, activity: message };
    loading.value = false;
    return;
  }
  loading.value = true;
  errors.value = { materials: "", searches: "", activity: "" };
  // 三个接口互不依赖：并行请求，任意一个失败不影响其余卡片展示。
  const [materialResult, searchResult, activityResult] = await Promise.allSettled([
    fetchMaterialStats(courseId.value, params.value),
    fetchSearchStats(courseId.value, params.value),
    fetchActivityStats(courseId.value, params.value),
  ]);
  if (materialResult.status === "fulfilled") {
    material.value = materialResult.value.data;
    timezone.value = materialResult.value.data.range.timezone;
  } else {
    material.value = null;
    errors.value.materials = errorText(materialResult.reason, "资料统计加载失败，请稍后重试");
  }
  if (searchResult.status === "fulfilled") {
    search.value = searchResult.value.data;
  } else {
    search.value = null;
    errors.value.searches = errorText(searchResult.reason, "检索统计加载失败，请稍后重试");
  }
  if (activityResult.status === "fulfilled") {
    activity.value = activityResult.value.data;
  } else {
    activity.value = null;
    errors.value.activity = errorText(activityResult.reason, "学习活跃度加载失败，请稍后重试");
  }
  loading.value = false;
}

function onRangeChange(value: { start_date: string; end_date: string }): void {
  params.value = value;
  void load();
}

const dateRangeText = computed(() => {
  const range = search.value?.range ?? material.value?.range;
  return range ? `${range.start_date} 至 ${range.end_date}` : "";
});

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  if (size < 1024 * 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`;
  return `${(size / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

/** 后端时间为 UTC；按接口返回的时区（APP_TIMEZONE）显示。 */
function formatDateTime(value: string): string {
  const date = new Date(value.endsWith("Z") ? value : `${value}Z`);
  return new Intl.DateTimeFormat("zh-CN", { timeZone: timezone.value, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(date);
}

function formatAverage(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

onMounted(() => void load());
</script>

<template>
  <main class="dashboard">
    <header class="dashboard__header">
      <div>
        <h1 class="dashboard__title">学习看板</h1>
        <p v-if="dateRangeText" class="dashboard__subtitle">统计范围：{{ dateRangeText }}</p>
      </div>
      <StatsRangePicker :disabled="loading" @change="onRangeChange" />
    </header>

    <p v-if="isAdmin" class="dashboard__notice">你以管理员身份查看该课程的统计。管理员可以查看全部课程的统计与学生检索明细，但不能访问课程资料内容、下载与课程内检索。</p>

    <p v-if="loading" class="dashboard__state">正在加载统计数据…</p>

    <!-- 学习活跃度（API-20） -->
    <section class="card" aria-label="学习活跃度">
      <h2 class="card__title">学习活跃度</h2>
      <p v-if="errors.activity" class="card__error">{{ errors.activity }}</p>
      <p v-else-if="!activity" class="card__state">暂无数据</p>
      <template v-else>
        <div class="metrics">
          <div class="metric">
            <span class="metric__value">{{ activity.active_student_count }}</span>
            <span class="metric__label">活跃学生数</span>
          </div>
          <div class="metric">
            <span class="metric__value">{{ activity.student_search_count }}</span>
            <span class="metric__label">学生检索次数</span>
          </div>
          <div class="metric">
            <span class="metric__value">{{ formatAverage(activity.avg_searches_per_student) }}</span>
            <span class="metric__label">人均检索次数</span>
          </div>
        </div>
        <h3 class="card__subtitle">每日活跃学生趋势</h3>
        <TrendChart :data="activity.daily_active_students" series-name="活跃学生" color="#0d9488" />
        <p class="card__note">仅统计课程内在读学生；教师与助教的检索不计入。</p>
      </template>
    </section>

    <!-- 检索统计（API-19） -->
    <section class="card" aria-label="检索统计">
      <h2 class="card__title">检索统计</h2>
      <p v-if="errors.searches" class="card__error">{{ errors.searches }}</p>
      <p v-else-if="!search" class="card__state">暂无数据</p>
      <template v-else>
        <div class="metrics">
          <div class="metric">
            <span class="metric__value">{{ search.total_search_count }}</span>
            <span class="metric__label">检索总次数</span>
          </div>
        </div>
        <div class="dashboard__charts">
          <div class="panel">
            <h3 class="card__subtitle">检索次数趋势</h3>
            <TrendChart :data="search.daily_search_counts" series-name="检索次数" color="#2563eb" />
          </div>
          <div class="panel">
            <h3 class="card__subtitle">高频检索词</h3>
            <QueryBarChart :data="search.top_queries" color="#2563eb" />
          </div>
          <div class="panel">
            <h3 class="card__subtitle">未命中检索词（零结果）</h3>
            <QueryBarChart :data="search.zero_result_queries" color="#d97706" empty-text="所选日期范围内没有零结果检索" />
          </div>
        </div>
      </template>
    </section>

    <!-- 资料统计（API-18） -->
    <section class="card" aria-label="资料统计">
      <h2 class="card__title">资料统计</h2>
      <p v-if="errors.materials" class="card__error">{{ errors.materials }}</p>
      <p v-else-if="!material" class="card__state">暂无数据</p>
      <template v-else>
        <div class="metrics">
          <div class="metric">
            <span class="metric__value">{{ material.total_count }}</span>
            <span class="metric__label">资料总数</span>
          </div>
          <div class="metric">
            <span class="metric__value">{{ formatBytes(material.total_size_bytes) }}</span>
            <span class="metric__label">资料总大小</span>
          </div>
          <div class="metric">
            <span class="metric__value">{{ material.view_count }}</span>
            <span class="metric__label">查看次数</span>
          </div>
          <div class="metric">
            <span class="metric__value">{{ material.download_count }}</span>
            <span class="metric__label">下载次数</span>
          </div>
        </div>
        <div class="dashboard__charts">
          <div class="panel">
            <h3 class="card__subtitle">按状态</h3>
            <ul v-if="Object.keys(material.status_counts).length" class="breakdown">
              <li v-for="(count, status) in material.status_counts" :key="status">
                <span>{{ STATUS_LABELS[status] ?? status }}</span>
                <strong>{{ count }}</strong>
              </li>
            </ul>
            <p v-else class="card__state">暂无资料</p>
          </div>
          <div class="panel">
            <h3 class="card__subtitle">按类型</h3>
            <ul v-if="Object.keys(material.file_type_counts).length" class="breakdown">
              <li v-for="(count, ext) in material.file_type_counts" :key="ext">
                <span>{{ ext }}</span>
                <strong>{{ count }}</strong>
              </li>
            </ul>
            <p v-else class="card__state">暂无资料</p>
          </div>
        </div>
        <h3 class="card__subtitle">最近上传</h3>
        <table v-if="material.recent_uploads.length" class="table">
          <thead>
            <tr>
              <th>标题</th>
              <th>类型</th>
              <th>大小</th>
              <th>状态</th>
              <th>上传时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in material.recent_uploads" :key="item.id">
              <td>{{ item.title }}</td>
              <td>{{ item.file_ext }}</td>
              <td>{{ formatBytes(item.size_bytes) }}</td>
              <td>{{ STATUS_LABELS[item.status] ?? item.status }}</td>
              <td>{{ formatDateTime(item.created_at) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="card__state">暂无资料</p>
        <p class="card__note">资料总数、状态、类型与大小为当前全部资料；查看与下载次数为所选日期范围内的合计。</p>
      </template>
    </section>

    <nav class="dashboard__links">
      <RouterLink :to="`/courses/${courseId}/stats/search-logs`">查看学生检索明细</RouterLink>
    </nav>
  </main>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 1280px;
  margin: 0 auto;
  padding: 24px;
}

.dashboard__header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}

.dashboard__title {
  margin: 0;
  font-size: 22px;
  font-weight: 600;
  color: #1f1f1f;
}

.dashboard__subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: #8c8c8c;
}

.dashboard__notice,
.dashboard__state {
  margin: 0;
  padding: 10px 12px;
  border-radius: 6px;
  background: #fff7e6;
  color: #ad4e00;
  font-size: 14px;
}

.dashboard__state {
  background: #f5f5f5;
  color: #595959;
}

.dashboard__charts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.dashboard__links {
  display: flex;
  gap: 16px;
  font-size: 14px;
}

.card {
  padding: 20px;
  border: 1px solid #f0f0f0;
  border-radius: 8px;
  background: #fff;
}

.card__title {
  margin: 0 0 16px;
  font-size: 17px;
  font-weight: 600;
  color: #1f1f1f;
}

.card__subtitle {
  margin: 12px 0 8px;
  font-size: 14px;
  font-weight: 600;
  color: #595959;
}

.card__note {
  margin: 12px 0 0;
  font-size: 12px;
  color: #8c8c8c;
}

.card__error,
.card__state {
  margin: 0;
  font-size: 14px;
  color: #8c8c8c;
}

.card__error {
  padding: 10px 12px;
  border-radius: 6px;
  background: #fff1f0;
  color: #cf1322;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 16px;
  border-radius: 6px;
  background: #fafafa;
}

.metric__value {
  font-size: 24px;
  font-weight: 600;
  color: #1f1f1f;
}

.metric__label {
  font-size: 13px;
  color: #8c8c8c;
}

.panel {
  min-width: 0;
}

.breakdown {
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 14px;
}

.breakdown li {
  display: flex;
  justify-content: space-between;
  padding: 8px 12px;
  border-bottom: 1px solid #f5f5f5;
}

.table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.table th,
.table td {
  padding: 8px 12px;
  border-bottom: 1px solid #f0f0f0;
  text-align: left;
}

.table th {
  background: #fafafa;
  color: #595959;
  font-weight: 500;
}
</style>
