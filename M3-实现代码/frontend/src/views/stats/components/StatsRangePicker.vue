<script setup lang="ts">
/**
 * 日期范围选择：默认最近 30 天（含今天），最长 90 天。快捷选项 + 自定义起止日期。
 * 前端只做基础提示；最终以参数形式交给后端校验（不合法时后端返回 422 与中文提示）。
 */
import { computed, ref } from "vue";

import { MAX_STATS_DAYS } from "@/api/stats";

const emit = defineEmits<{ change: [value: { start_date: string; end_date: string }] }>();

withDefaults(defineProps<{ disabled?: boolean }>(), { disabled: false });

const PRESETS = [
  { label: "近 7 天", days: 7 },
  { label: "近 30 天", days: 30 },
  { label: "近 90 天", days: 90 },
];
const DEFAULT_PRESET_DAYS = 30;

function localIso(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

/** 浏览器本地日期。与后端的 Asia/Shanghai 自然日不一致时，后端会返回 422 并给出提示。 */
const today = localIso(new Date());

function daysAgo(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return localIso(date);
}

const start_date = ref(daysAgo(DEFAULT_PRESET_DAYS - 1));
const end_date = ref(today);
const hint = ref("");

const activePreset = computed(() => PRESETS.find((item) => start_date.value === daysAgo(item.days - 1) && end_date.value === today)?.label ?? "");

function validate(): string {
  if (!start_date.value || !end_date.value) return "请选择开始日期和结束日期";
  if (start_date.value > end_date.value) return "开始日期不能晚于结束日期";
  if (end_date.value > today) return "结束日期不能晚于今天";
  const span = (new Date(end_date.value).getTime() - new Date(start_date.value).getTime()) / 86_400_000 + 1;
  if (span > MAX_STATS_DAYS) return `日期范围最长 ${MAX_STATS_DAYS} 天`;
  return "";
}

function apply(): void {
  hint.value = validate();
  if (!hint.value) emit("change", { start_date: start_date.value, end_date: end_date.value });
}

function choosePreset(days: number): void {
  start_date.value = daysAgo(days - 1);
  end_date.value = today;
  apply();
}
</script>

<template>
  <div class="range-picker">
    <div class="range-picker__presets">
      <button
        v-for="item in PRESETS"
        :key="item.days"
        type="button"
        class="range-picker__preset"
        :class="{ 'range-picker__preset--active': activePreset === item.label }"
        :disabled="disabled"
        @click="choosePreset(item.days)"
      >
        {{ item.label }}
      </button>
    </div>
    <label class="range-picker__field">
      开始日期
      <input v-model="start_date" type="date" :max="end_date" :disabled="disabled" @change="apply" />
    </label>
    <span class="range-picker__field">至</span>
    <label class="range-picker__field">
      结束日期
      <input v-model="end_date" type="date" :min="start_date" :max="today" :disabled="disabled" @change="apply" />
    </label>
    <span v-if="hint" class="range-picker__hint range-picker__hint--error">{{ hint }}</span>
    <span v-else class="range-picker__hint">按 {{ DEFAULT_PRESET_DAYS }} 天默认范围统计；最长 {{ MAX_STATS_DAYS }} 天</span>
  </div>
</template>

<style scoped>
.range-picker {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.range-picker__presets {
  display: inline-flex;
  overflow: hidden;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
}

.range-picker__preset {
  padding: 6px 12px;
  border: 0;
  border-right: 1px solid #d9d9d9;
  background: #fff;
  color: #1f1f1f;
  cursor: pointer;
}

.range-picker__preset:last-child {
  border-right: 0;
}

.range-picker__preset--active {
  background: #e6f0ff;
  color: #1d4ed8;
  font-weight: 600;
}

.range-picker__field {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: #595959;
}

.range-picker__field input {
  padding: 5px 8px;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  font-size: 14px;
}

.range-picker__hint {
  font-size: 12px;
  color: #8c8c8c;
}

.range-picker__hint--error {
  color: #d4380d;
}
</style>
