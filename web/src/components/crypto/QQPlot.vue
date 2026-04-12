<template>
  <div class="chart-card">
    <header><strong>QQ Plot</strong><span>{{ points.length }} points</span></header>
    <v-chart v-if="points.length" class="chart" :option="option" autoresize />
    <div v-else class="empty">No QQ data</div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import VChart from 'vue-echarts';
import { use } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { ScatterChart, LineChart } from 'echarts/charts';
import { GridComponent, TooltipComponent } from 'echarts/components';
use([CanvasRenderer, ScatterChart, LineChart, GridComponent, TooltipComponent]);
const props = defineProps({ payload: { type: Object, default: () => ({ points: [] }) } });
const points = computed(() => props.payload.points || []);
const option = computed(() => {
  const data = points.value.map((p) => [p.theoretical, p.sample]);
  const xs = data.map((p) => p[0]).filter((v) => v != null);
  const ys = data.map((p) => p[1]).filter((v) => v != null);
  const min = Math.min(...xs, ...ys);
  const max = Math.max(...xs, ...ys);
  return { tooltip: {}, grid: { left: 45, right: 20, top: 20, bottom: 35 }, xAxis: { name: 'Theoretical' }, yAxis: { name: 'Sample' }, series: [{ type: 'scatter', data }, { type: 'line', data: [[min, min], [max, max]], symbol: 'none' }] };
});
</script>

<style scoped>.chart-card{display:grid;gap:.5rem}.chart{height:240px}header{display:flex;justify-content:space-between;color:#2b261d}.empty{color:#6a6255}</style>
