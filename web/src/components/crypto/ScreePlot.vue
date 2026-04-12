<template>
  <div class="chart-card">
    <header><strong>Scree Plot</strong><span>{{ points.length }} components</span></header>
    <v-chart v-if="points.length" class="chart" :option="option" autoresize />
    <div v-else class="empty">No scree data</div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import VChart from 'vue-echarts';
import { use } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { BarChart, LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';

use([CanvasRenderer, BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent]);

const props = defineProps({
  points: { type: Array, default: () => [] },
});

const option = computed(() => ({
  tooltip: { trigger: 'axis' },
  legend: { top: 0 },
  grid: { left: 45, right: 20, top: 36, bottom: 35 },
  xAxis: { type: 'category', data: props.points.map((item) => `PC${item.component}`) },
  yAxis: [
    { type: 'value', name: 'Eigenvalue' },
    { type: 'value', name: 'Explained', min: 0, max: 1 },
  ],
  series: [
    { type: 'bar', name: 'Eigenvalue', data: props.points.map((item) => item.eigenvalue) },
    { type: 'line', name: 'Explained ratio', yAxisIndex: 1, data: props.points.map((item) => item.explained_variance_ratio), smooth: true },
  ],
}));
</script>

<style scoped>
.chart-card{display:grid;gap:.5rem}
.chart{height:240px}
header{display:flex;justify-content:space-between;color:#2b261d}
.empty{color:#6a6255}
</style>
