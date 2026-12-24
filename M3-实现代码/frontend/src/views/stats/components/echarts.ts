/**
 * ECharts 按需注册（折线图、条形图、坐标轴、提示框、Canvas 渲染）。
 * 【ADAPT】需要在 package.json 中加入依赖 echarts（共享文件，需组长确认后安装）。
 */
import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([LineChart, BarChart, GridComponent, TooltipComponent, CanvasRenderer]);

export { echarts };
export type ChartOption = echarts.EChartsCoreOption;
