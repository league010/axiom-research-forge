<template>
  <section class="panel-card">
    <header>
      <p class="eyebrow">Statistical Diagnostics</p>
      <h3>Distribution / Dependence / Tail / Robust Mean</h3>
    </header>
    <div v-if="payload.status === 'insufficient_data'" class="empty">{{ payload.reason || 'Insufficient data' }}</div>
    <template v-else>
      <div class="metrics-grid">
        <article v-for="card in payload.summary_cards || []" :key="card.key" class="metric-card">
          <span>{{ card.label }}</span>
          <strong>{{ fmt(card.value) }}</strong>
          <small>{{ card.why || card.detail || '' }}</small>
        </article>
      </div>
      <SignificancePanel :ci="payload.confidence_interval || {}" :ttest="payload.ttest || {}" />
      <div class="test-grid">
        <article v-for="item in (payload.diagnostic_cards || [])" :key="item.key" class="test-card">
          <strong>{{ item.label }}</strong>
          <span>stat {{ fmt(item.statistic) }}</span>
          <span>p {{ fmt(item.p_value) }}</span>
          <small>{{ item.status }}</small>
        </article>
      </div>
      <div class="chart-grid">
        <QQPlot :payload="payload.qq_plot || {}" />
        <AutoCorrelationChart title="ACF" :payload="payload.acf || {}" />
        <AutoCorrelationChart title="PACF" :payload="payload.pacf || {}" />
      </div>
      <div v-if="payload.warnings?.length || payload.next_actions?.length" class="notes-grid">
        <article class="note-card warning" v-if="payload.warnings?.length">
          <strong>Warnings</strong>
          <ul><li v-for="item in payload.warnings" :key="item">{{ item }}</li></ul>
        </article>
        <article class="note-card" v-if="payload.next_actions?.length">
          <strong>Next</strong>
          <ul><li v-for="item in payload.next_actions" :key="item">{{ item }}</li></ul>
        </article>
      </div>
    </template>
  </section>
</template>

<script setup>
import AutoCorrelationChart from './AutoCorrelationChart.vue';
import QQPlot from './QQPlot.vue';
import SignificancePanel from './SignificancePanel.vue';

defineProps({ payload: { type: Object, default: () => ({ status: 'insufficient_data' }) } });

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(5));
</script>

<style scoped>
.panel-card,.metrics-grid,.notes-grid{display:grid;gap:.85rem}
.eyebrow{margin:0;color:var(--clinical-text-muted);font-size:.68rem;font-weight:800;text-transform:uppercase;letter-spacing:.08em}
h3{margin:.1rem 0 0;color:var(--clinical-primary);font-family:"Public Sans",sans-serif;text-transform:uppercase;letter-spacing:.06em}
.metrics-grid{grid-template-columns:repeat(5,minmax(0,1fr));gap:.7rem}
.metric-card,.test-card,.empty,.note-card{display:grid;gap:.25rem;padding:.8rem;background:var(--clinical-surface-lowest);border-radius:var(--clinical-radius-sm)}
.metric-card span,.metric-card small,.test-card span,.test-card small,.empty,.note-card li{color:var(--clinical-text-muted)}
.test-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.7rem}
.chart-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem}
.note-card.warning{background:color-mix(in srgb,var(--clinical-warning) 12%,var(--clinical-surface-lowest))}
.note-card ul{margin:0;padding-left:1rem;display:grid;gap:.3rem}
@media(max-width:1180px){.chart-grid,.test-grid,.metrics-grid{grid-template-columns:1fr 1fr}}
@media(max-width:900px){.chart-grid,.test-grid,.metrics-grid,.notes-grid{grid-template-columns:1fr}}
</style>
