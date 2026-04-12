<template>
  <section class="panel-card">
    <header><p class="eyebrow">Statistical Diagnostics</p><h3>QQ / ACF / PACF / Significance</h3></header>
    <div v-if="payload.status === 'insufficient_data'" class="empty">{{ payload.reason || 'Insufficient data' }}</div>
    <template v-else>
      <SignificancePanel :ci="payload.confidence_interval || {}" :ttest="payload.ttest || {}" />
      <div class="test-grid">
        <article v-for="item in diagnosticCards" :key="item.key" class="test-card">
          <strong>{{ item.label }}</strong>
          <span>stat {{ fmt(item.statistic) }}</span>
          <span>p {{ fmt(item.pValue) }}</span>
          <small>{{ item.status }}</small>
        </article>
      </div>
      <div class="chart-grid">
        <QQPlot :payload="payload.qq_plot || {}" />
        <AutoCorrelationChart title="ACF" :payload="payload.acf || {}" />
        <AutoCorrelationChart title="PACF" :payload="payload.pacf || {}" />
      </div>
    </template>
  </section>
</template>

<script setup>
import AutoCorrelationChart from './AutoCorrelationChart.vue';
import QQPlot from './QQPlot.vue';
import SignificancePanel from './SignificancePanel.vue';
import { computed } from 'vue';

const props = defineProps({ payload: { type: Object, default: () => ({ status: 'insufficient_data' }) } });

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(5));
const yesNo = (value, positiveLabel, negativeLabel) => (value ? positiveLabel : negativeLabel);
const diagnosticCards = computed(() => [
  {
    key: 'ljung_box',
    label: 'Ljung-Box',
    statistic: props.payload?.ljung_box?.statistic,
    pValue: props.payload?.ljung_box?.p_value,
    status: yesNo(props.payload?.ljung_box?.significant, 'autocorrelation detected', 'no strong autocorrelation'),
  },
  {
    key: 'adf',
    label: 'ADF',
    statistic: props.payload?.adf?.statistic,
    pValue: props.payload?.adf?.p_value,
    status: yesNo(props.payload?.adf?.stationary, 'stationary', 'unit root not rejected'),
  },
  {
    key: 'kpss',
    label: 'KPSS',
    statistic: props.payload?.kpss?.statistic,
    pValue: props.payload?.kpss?.p_value,
    status: yesNo(props.payload?.kpss?.stationary, 'stationary', 'trend/non-stationary risk'),
  },
  {
    key: 'arch_effect',
    label: 'ARCH',
    statistic: props.payload?.arch_effect?.statistic,
    pValue: props.payload?.arch_effect?.p_value,
    status: yesNo(props.payload?.arch_effect?.effect_detected, 'heteroskedasticity detected', 'no strong ARCH effect'),
  },
]);
</script>

<style scoped>
.panel-card{display:grid;gap:.85rem}
.eyebrow{margin:0;color:#8a5b08;font-size:.78rem;font-weight:800;text-transform:uppercase}
h3{margin:.1rem 0 0}
.test-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.7rem}
.test-card{border:1px solid rgba(42,30,11,.12);border-radius:1rem;padding:.8rem;background:#fffdfa;display:grid;gap:.2rem}
.test-card span,.test-card small,.empty{color:#6a6255}
.chart-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem}
.empty{border:1px dashed rgba(42,30,11,.2);border-radius:1rem;padding:1rem}
@media(max-width:1180px){.chart-grid,.test-grid{grid-template-columns:1fr 1fr}}
@media(max-width:900px){.chart-grid,.test-grid{grid-template-columns:1fr}}
</style>
