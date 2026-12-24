<script setup lang="ts">
/**
 * 图表基类：负责初始化、随数据更新、窗口缩放与销毁；空数据显示占位文字。
 * 所有图表组件（TrendChart、QueryBarChart）基于本组件，页面不直接操作 ECharts。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import { echarts, type ChartOption } from "./echarts";

const props = withDefaults(defineProps<{ option: ChartOption; empty: boolean; height?: string; emptyText?: string }>(), {
  height: "280px",
  emptyText: "所选日期范围内暂无数据",
});

const container = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;

const render = () => {
  if (!container.value) return;
  chart = chart ?? echarts.init(container.value);
  chart.setOption(props.option, true);
};

onMounted(async () => {
  await nextTick();
  render();
  window.addEventListener("resize", resize);
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", resize);
  chart?.dispose();
  chart = null;
});

const resize = () => chart?.resize();

watch(
  () => props.option,
  async () => {
    await nextTick();
    render();
  },
  { deep: true },
);

const style = computed(() => ({ height: props.height }));
</script>

<template>
  <div class="base-chart">
    <div ref="container" class="base-chart__canvas" :class="{ 'base-chart__canvas--hidden': empty }" :style="style"></div>
    <p v-if="empty" class="base-chart__empty">{{ emptyText }}</p>
  </div>
</template>

<style scoped>
.base-chart {
  position: relative;
  width: 100%;
}

.base-chart__canvas {
  width: 100%;
}

/* 空数据时保留占位尺寸但隐藏坐标轴，只显示提示文字 */
.base-chart__canvas--hidden {
  visibility: hidden;
}

.base-chart__empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
  color: #8c8c8c;
  font-size: 14px;
  pointer-events: none;
}
</style>
