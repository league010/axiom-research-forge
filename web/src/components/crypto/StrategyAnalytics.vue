<template>
  <section class="crypto-analysis-card">
    <header class="card-head">
      <div>
        <p class="eyebrow">Strategy Analytics</p>
        <h3>Rolling PnL / Exposure / Drawdown / Contribution</h3>
      </div>
    </header>

    <div class="metrics-grid">
      <article v-for="card in cards" :key="card.key" class="metric">
        <span>{{ card.label }}</span>
        <strong>{{ fmt(card.value) }}</strong>
        <small>{{ card.why || card.detail || '' }}</small>
      </article>
    </div>

    <div class="columns">
      <section class="column">
        <h4>PnL & exposure</h4>
        <article v-for="row in pnlRows.slice(0, limit)" :key="row.datetime || row.index" class="item-card">
          <strong>{{ row.datetime || row.index }}</strong>
          <small>{{ fmt(row.curve || row.value) }}</small>
        </article>
      </section>
      <section class="column">
        <h4>Top contributors</h4>
        <article v-for="row in contributorRows.slice(0, limit)" :key="row.symbol" class="item-card">
          <strong>{{ row.symbol }}</strong>
          <small>{{ fmt(row.pnl) }}</small>
        </article>
      </section>
      <section class="column">
        <h4>Regime & turnover</h4>
        <article v-for="row in regimeRows.slice(0, limit)" :key="row.regime || row.datetime" class="item-card">
          <strong>{{ row.regime || row.datetime }}</strong>
          <small>
            <template v-if="row.regime">count {{ row.count || '-' }} · vol {{ fmt(row.volatility_mean) }}</template>
            <template v-else>turnover {{ fmt(row.turnover) }}</template>
          </small>
        </article>
      </section>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  strategies: { type: Array, default: () => [] },
  approvals: { type: Array, default: () => [] },
  orders: { type: Array, default: () => [] },
  positions: { type: Array, default: () => [] },
  limit: { type: Number, default: 4 },
  payload: { type: Object, default: () => ({}) },
});

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(4));
const cards = computed(() => props.payload?.summary_cards || [
  { key: 'strategies', label: 'Strategies', value: props.strategies.length },
  { key: 'approvals', label: 'Approvals', value: props.approvals.length },
  { key: 'orders', label: 'Orders', value: props.orders.length },
  { key: 'positions', label: 'Positions', value: props.positions.length },
]);
const pnlRows = computed(() => props.payload?.charts?.find((item) => item.key === 'pnl_curve')?.rows || []);
const contributorRows = computed(() => props.payload?.tables?.contributors?.rows || []);
const regimeRows = computed(() => props.payload?.tables?.regimes?.rows || props.payload?.tables?.turnover_profile?.rows || []);
</script>

<style scoped>
.crypto-analysis-card,
.columns,
.column {
  display: grid;
  gap: 0.9rem;
}

.card-head,
.item-card {
  display: grid;
  gap: 0.35rem;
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
.item-card {
  padding: 0.82rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.metric span,
.metric small,
.item-card small {
  color: var(--clinical-text-muted);
}

.columns {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

@media (max-width: 1180px) {
  .metrics-grid,
  .columns {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 900px) {
  .metrics-grid,
  .columns {
    grid-template-columns: 1fr;
  }
}
</style>
