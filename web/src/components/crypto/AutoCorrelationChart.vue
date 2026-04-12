<template>
  <div class="chart-card">
    <header><strong>{{ title }}</strong><span>{{ values.length }} lags</span></header>
    <v-chart v-if="values.length" class="chart" :option="option" autoresize />
    <div v-else class="empty">No correlation data</div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import VChart from 'vue-echarts';
import { use } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { BarChart } from 'echarts/charts';
import { GridComponent, TooltipComponent } from 'echarts/components';
use([CanvasRenderer, BarChart, GridComponent, TooltipComponent]);
const props = defineProps({ title: { type: String, default: 'ACF' }, payload: { type: Object, default: () => ({ lags: [], values: [] }) } });
const values = computed(() => props.payload.values || []);
const option = computed(() => ({ tooltip: {}, grid: { left: 45, right: 20, top: 20, bottom: 35 }, xAxis: { type: 'category', data: props.payload.lags || [] }, yAxis: { min: -1, max: 1 }, series: [{ type: 'bar', data: values.value }] }));
</script>

<style scoped>.chart-card{display:grid;gap:.5rem}.chart{height:220px}header{display:flex;justify-content:space-between;color:#2b261d}.empty{color:#6a6255}</style>
