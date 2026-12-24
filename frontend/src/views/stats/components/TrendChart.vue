<script setup lang="ts">
/** 日趋势折线图：检索次数 / 日活跃学生。数据由后端按本地自然日补齐 0，直接绘制。 */
import { computed } from "vue";

import type { DailyCount } from "@/api/stats";

import BaseChart from "./BaseChart.vue";
import type { ChartOption } from "./echarts";

const props = withDefaults(defineProps<{ data: DailyCount[]; seriesName: string; color?: string; height?: string }>(), {
  color: "#2563eb",
  height: "280px",
});

const total = computed(() => props.data.reduce((sum, item) => sum + item.count, 0));

const option = computed<ChartOption>(() => ({
  grid: { left: 48, right: 16, top: 24, bottom: 32 },
  tooltip: { trigger: "axis" },
  xAxis: { type: "category", boundaryGap: false, data: props.data.map((item) => item.date.slice(5)) },
  yAxis: { type: "value", minInterval: 1 },
  series: [
    {
      name: props.seriesName,
      type: "line",
      smooth: false,
      showSymbol: props.data.length <= 31,
      data: props.data.map((item) => item.count),
      itemStyle: { color: props.color },
      areaStyle: { color: props.color, opacity: 0.08 },
    },
  ],
}));
</script>

<template>
  <BaseChart :option="option" :empty="total === 0" :height="height" />
</template>
