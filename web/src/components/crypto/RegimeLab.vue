<template>
  <section class="regime-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Regime Lab</p>
        <h3>Market State Slicing</h3>
      </div>
    </header>
    <div class="metric-strip">
      <span v-for="card in cards" :key="card.key">{{ card.label }} {{ fmt(card.value) }}</span>
    </div>
    <div class="table-list">
      <article v-for="row in regimeRows.slice(0, 6)" :key="row.regime" class="row-card">
        <strong>{{ row.regime }}</strong>
        <small>count {{ row.count }} | vol {{ fmt(row.volatility_mean) }} | funding {{ fmt(row.funding_mean) }}</small>
      </article>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  datasets: { type: Array, default: () => [] },
  backtests: { type: Array, default: () => [] },
  artifacts: { type: Array, default: () => [] },
  payload: { type: Object, default: () => ({}) },
});

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(4));
const cards = computed(() => props.payload?.summary_cards || [
  { key: 'datasets', label: 'Datasets', value: props.datasets.length },
  { key: 'backtests', label: 'Backtests', value: props.backtests.length },
  { key: 'artifacts', label: 'Artifacts', value: props.artifacts.length },
]);
const regimeRows = computed(() => props.payload?.tables?.regime_summary?.rows || props.payload?.tables?.regimes?.rows || []);
</script>

<style scoped>
.regime-panel,.metric-strip,.table-list{display:grid;gap:.6rem}
.panel-head{display:flex;justify-content:space-between;gap:.6rem;align-items:flex-start;flex-wrap:wrap}
.eyebrow{margin:0;color:var(--clinical-text-muted);font-size:.68rem;font-weight:800;text-transform:uppercase;letter-spacing:.08em}
h3{margin:0;color:var(--clinical-primary);font-family:"Public Sans",sans-serif;text-transform:uppercase;letter-spacing:.06em}
.metric-strip{grid-template-columns:repeat(4,minmax(0,1fr));gap:.45rem}
.metric-strip span,.row-card{display:inline-flex;align-items:center;justify-content:center;padding:.24rem .55rem;background:var(--clinical-surface-container);border-radius:var(--clinical-radius-sm);font-size:.72rem;font-weight:700;color:var(--clinical-text-muted)}
.row-card{display:grid;justify-content:flex-start;padding:.75rem;background:var(--clinical-surface-lowest)}
@media(max-width:900px){.metric-strip{grid-template-columns:1fr 1fr}}
@media(max-width:640px){.metric-strip{grid-template-columns:1fr}}
</style>
