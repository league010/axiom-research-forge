<template>
  <section class="quality-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Trade Quality</p>
        <h3>Order Lifecycle / Slippage / Fill Profile</h3>
      </div>
    </header>

    <div class="metric-grid">
      <article v-for="card in cards" :key="card.key" class="metric-card">
        <span>{{ card.label }}</span>
        <strong>{{ fmt(card.value) }}</strong>
        <small>{{ card.why || card.detail || '' }}</small>
      </article>
    </div>

    <div class="table-list">
      <article v-for="row in lifecycleRows.slice(0, 6)" :key="row.status || row.event_type || row.order_id" class="row-card">
        <strong>{{ row.symbol || row.status || row.order_id }}</strong>
        <small>
          <template v-if="row.event_type">{{ row.event_type }} | {{ row.status || '-' }} | {{ fmt(row.quantity || row.event_qty) }}</template>
          <template v-else>{{ row.count || '-' }} orders | qty {{ fmt(row.quantity) }}</template>
        </small>
      </article>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  orders: { type: Array, default: () => [] },
  positions: { type: Array, default: () => [] },
  artifacts: { type: Array, default: () => [] },
  payload: { type: Object, default: () => ({}) },
});

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(4));
const cards = computed(() => props.payload?.summary_cards || [
  { key: 'orders', label: 'Orders', value: props.orders.length },
  { key: 'positions', label: 'Positions', value: props.positions.length },
  { key: 'artifacts', label: 'Artifacts', value: props.artifacts.length },
]);
const lifecycleRows = computed(() => (
  props.payload?.tables?.lifecycle_buckets?.rows
  || props.payload?.tables?.timeline?.rows
  || []
));
</script>

<style scoped>
.quality-panel,
.metric-grid,
.table-list {
  display: grid;
  gap: 0.6rem;
}

.panel-head {
  display: flex;
  justify-content: space-between;
  gap: 0.6rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0;
  color: var(--clinical-text-muted);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

h3 {
  margin: 0;
  color: var(--clinical-primary);
  font-family: "Public Sans", sans-serif;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.metric-grid {
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0.45rem;
}

.metric-card,
.row-card {
  display: grid;
  gap: 0.2rem;
  padding: 0.75rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.metric-card span,
.metric-card small,
.row-card small {
  color: var(--clinical-text-muted);
}

@media (max-width: 1180px) {
  .metric-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 640px) {
  .metric-grid {
    grid-template-columns: 1fr;
  }
}
</style>
