<template>
  <section class="crypto-analysis-card">
    <header class="card-head">
      <div>
        <p class="eyebrow">Model Diagnostics</p>
        <h3>Validation / Test / Calibration / Feature Stability</h3>
      </div>
    </header>

    <div v-if="!cards.length && !peerRows.length" class="empty-state">
      <strong>No model diagnostics</strong>
      <p>{{ emptyLabel }}</p>
    </div>

    <div v-else class="content-grid">
      <div class="metrics-grid">
        <article v-for="card in cards" :key="card.key" class="metric">
          <span>{{ card.label }}</span>
          <strong>{{ fmt(card.value) }}</strong>
          <small>{{ card.why || card.detail || '' }}</small>
        </article>
      </div>

      <div class="list">
        <article v-for="item in peerRows.slice(0, limit)" :key="item.model_run_id || item.name" class="row-card">
          <div class="row-head">
            <div>
              <strong class="truncate-id" :title="item.name || item.model_run_id">{{ item.name || item.model_run_id }}</strong>
              <p>{{ item.status || '-' }}</p>
            </div>
            <span class="status" :class="tone(item.validation_metric)">{{ toneLabel(item.validation_metric) }}</span>
          </div>
          <div class="row-metrics">
            <span>Validation {{ fmt(item.validation_metric) }}</span>
            <span>Test {{ fmt(item.test_metric) }}</span>
            <span>Calibration {{ fmt(item.calibration_error) }}</span>
            <span>Top {{ item.top_feature || '-' }}</span>
          </div>
        </article>
      </div>

      <div class="bench-grid">
        <section class="bench-panel">
          <h4>Calibration Bench</h4>
          <article v-for="row in calibrationRows.slice(0, 5)" :key="row.bucket" class="bench-row">
            <strong>{{ row.bucket }}</strong>
            <small>pred {{ fmt(row.prediction_mean) }} · realized {{ fmt(row.target_mean) }} · mae {{ fmt(row.mae) }}</small>
          </article>
          <div v-if="!calibrationRows.length" class="mini-empty">No calibration rows yet.</div>
        </section>

        <section class="bench-panel">
          <h4>Feature Stability</h4>
          <article v-for="row in featureRows.slice(0, 6)" :key="row.feature" class="bench-row">
            <strong>{{ row.feature }}</strong>
            <small>importance {{ fmt(row.importance) }}</small>
          </article>
          <div v-if="!featureRows.length" class="mini-empty">No feature importance rows yet.</div>
        </section>

        <section class="bench-panel">
          <h4>Why It Matters</h4>
          <article v-for="chart in chartRows.slice(0, 4)" :key="chart.key" class="bench-row">
            <strong>{{ chart.title }}</strong>
            <small>{{ chart.why }}</small>
          </article>
        </section>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  runs: { type: Array, default: () => [] },
  artifacts: { type: Array, default: () => [] },
  reports: { type: Array, default: () => [] },
  limit: { type: Number, default: 6 },
  payload: { type: Object, default: () => ({}) },
  emptyLabel: { type: String, default: 'Model diagnostics will populate after backend run records land.' },
});

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(4));
const cards = computed(() => props.payload?.summary_cards || []);
const peerRows = computed(() => props.payload?.tables?.model_peer_table?.rows || props.runs.map((item) => ({
  model_run_id: item.model_run_id,
  name: item.name,
  status: item.status,
  validation_metric: item.metrics?.validation_metric ?? item.validation_metric,
  test_metric: item.metrics?.test_metric ?? item.test_metric,
  calibration_error: item.metrics?.calibration_error ?? item.calibration_error,
})));
const calibrationRows = computed(() => props.payload?.tables?.calibration_proxy?.rows || []);
const featureRows = computed(() => props.payload?.tables?.feature_importance?.rows || []);
const chartRows = computed(() => props.payload?.charts || []);
const tone = (value) => ((Number(value) || 0) > 0.3 ? 'success' : (Number(value) || 0) <= 0 ? 'danger' : 'warn');
const toneLabel = (value) => ((Number(value) || 0) > 0.3 ? 'strong' : (Number(value) || 0) <= 0 ? 'weak' : 'mixed');
</script>

<style scoped>
.crypto-analysis-card,
.content-grid,
.list,
.bench-grid {
  display: grid;
  gap: 0.9rem;
}

.card-head,
.row-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0 0 0.15rem;
  color: var(--clinical-text-muted);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

h3,
h4 {
  margin: 0;
  color: var(--clinical-primary);
  font-family: "Public Sans", sans-serif;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0.65rem;
}

.metric,
.row-card,
.empty-state,
.bench-panel {
  display: grid;
  gap: 0.25rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.metric span,
.metric small,
.row-head p,
.row-metrics span,
.empty-state p,
.bench-row small,
.mini-empty {
  color: var(--clinical-text-muted);
  margin: 0;
  font-size: 0.88rem;
}

.row-metrics {
  display: flex;
  gap: 0.4rem 0.8rem;
  flex-wrap: wrap;
}

.status {
  padding: 0.24rem 0.55rem;
  border-radius: var(--clinical-radius-sm);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
}

.status.success {
  background: rgba(46, 164, 79, 0.15);
  color: var(--clinical-success);
}

.status.warn {
  background: rgba(255, 183, 3, 0.18);
  color: var(--clinical-warning);
}

.status.danger {
  background: rgba(214, 69, 59, 0.12);
  color: var(--clinical-danger);
}

.bench-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.bench-panel {
  gap: 0.55rem;
}

.bench-row {
  display: grid;
  gap: 0.2rem;
  padding: 0.65rem 0.75rem;
  background: var(--clinical-surface-container);
  border-radius: var(--clinical-radius-sm);
}

@media (max-width: 1180px) {
  .metrics-grid,
  .bench-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 900px) {
  .metrics-grid,
  .bench-grid {
    grid-template-columns: 1fr;
  }
}
</style>
