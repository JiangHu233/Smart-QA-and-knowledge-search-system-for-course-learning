<script setup lang="ts">
/** 检索词横向条形图：高频词 / 未命中词。检索词按普通文本渲染，不使用 v-html。 */
import { computed } from "vue";

import type { QueryCount } from "@/api/stats";

import BaseChart from "./BaseChart.vue";
import type { ChartOption } from "./echarts";

const props = withDefaults(defineProps<{ data: QueryCount[]; color?: string; emptyText?: string; height?: string }>(), {
  color: "#0d9488",
  emptyText: "所选日期范围内暂无数据",
  height: "300px",
});

// 横向条形图自下而上绘制，倒序后次数最多的检索词显示在最上方。
const ordered = computed(() => [...props.data].sort((a, b) => a.count - b.count || (a.query_text < b.query_text ? 1 : -1)));

const option = computed<ChartOption>(() => ({
  grid: { left: 8, right: 48, top: 8, bottom: 8, containLabel: true },
  tooltip: {
    trigger: "axis",
    axisPointer: { type: "shadow" },
    formatter: (params: unknown) => {
      const list = Array.isArray(params) ? params : [params];
      return list
        .map((item) => {
          const point = item as { name?: unknown; value?: unknown; dataIndex?: number };
          const full = ordered.value[point.dataIndex ?? -1]?.query_text ?? "";
          return `${full}<br/>次数：${point.value ?? 0}`;
        })
        .join("<br/>");
    },
  },
  xAxis: { type: "value", minInterval: 1 },
  yAxis: {
    type: "category",
    data: ordered.value.map((item) => (item.query_text.length > 14 ? `${item.query_text.slice(0, 14)}…` : item.query_text)),
    axisLabel: { width: 120, overflow: "truncate" },
  },
  series: [{ type: "bar", data: ordered.value.map((item) => item.count), itemStyle: { color: props.color }, barMaxWidth: 22 }],
}));
</script>

<template>
  <BaseChart :option="option" :empty="ordered.length === 0" :empty-text="emptyText" :height="height" />
</template>
