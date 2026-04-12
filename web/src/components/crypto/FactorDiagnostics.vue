<template>
  <section class="crypto-analysis-card">
    <header class="card-head">
      <div>
        <p class="eyebrow">Factor Diagnostics</p>
        <h3>IC / RankIC / Turnover / Stability</h3>
      </div>
    </header>

    <div v-if="!cards.length && !rows.length" class="empty-state">
      <strong>No factor diagnostics</strong>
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
        <article v-for="item in rows.slice(0, limit)" :key="item.backtest_id || item.factor || item.strategy_id" class="row-card">
          <div class="row-head">
            <div>
              <strong class="truncate-id" :title="item.factor || item.strategy_id || item.backtest_id">{{ item.factor || item.strategy_id || item.backtest_id }}</strong>
              <p class="truncate-id" :title="item.backtest_id || item.dataset_id || '-'">{{ item.backtest_id || item.dataset_id || '-' }}</p>
            </div>
            <span class="status" :class="tone(item.rank_ic ?? item.mean_rank_ic)">{{ toneLabel(item.rank_ic ?? item.mean_rank_ic) }}</span>
          </div>
          <div class="row-metrics">
            <span>RankIC {{ fmt(item.rank_ic ?? item.mean_rank_ic) }}</span>
            <span>Sharpe {{ fmt(item.sharpe) }}</span>
            <span>Turnover {{ fmt(item.turnover ?? item.turnover_mean) }}</span>
            <span>AnnRet {{ fmt(item.annualized_return_net) }}</span>
          </div>
        </article>
      </div>

      <div class="bench-grid">
        <section class="bench-panel">
          <h4>Window Stability</h4>
          <article v-for="row in windowRows.slice(0, 5)" :key="`${row.window}-${row.start}`" class="bench-row">
            <strong>{{ row.window || row.start || 'window' }}</strong>
            <small>rank_ic {{ fmt(row.rank_ic) }} · sharpe {{ fmt(row.sharpe) }} · ann_ret {{ fmt(row.annualized_return_net) }}</small>
          </article>
          <div v-if="!windowRows.length" class="mini-empty">No window stability rows yet.</div>
        </section>

        <section class="bench-panel">
          <h4>Regime Conditioning</h4>
          <article v-for="row in regimeRows.slice(0, 5)" :key="row.regime" class="bench-row">
            <strong>{{ row.regime }}</strong>
            <small>count {{ row.count || '-' }} · volatility {{ fmt(row.volatility_mean) }} · funding {{ fmt(row.funding_mean) }}</small>
          </article>
          <div v-if="!regimeRows.length" class="mini-empty">No regime-conditioned rows yet.</div>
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
  backtests: { type: Array, default: () => [] },
  limit: { type: Number, default: 6 },
  payload: { type: Object, default: () => ({}) },
  emptyLabel: { type: String, default: 'Backtests will appear here once the backend exposes them.' },
});

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(4));
const cards = computed(() => props.payload?.summary_cards || []);
const rows = computed(() => {
  const tableRows = props.payload?.tables?.backtest_leaderboard?.rows;
  if (Array.isArray(tableRows) && tableRows.length) return tableRows;
  return props.backtests.map((item) => ({
    backtest_id: item.backtest_id,
    strategy_id: item.strategy_id,
    rank_ic: item.metrics?.rank_ic,
    sharpe: item.metrics?.sharpe,
    turnover: item.metrics?.turnover,
    annualized_return_net: item.metrics?.annualized_return_net,
  }));
});
const windowRows = computed(() => props.payload?.tables?.window_metrics?.rows || []);
const regimeRows = computed(() => props.payload?.tables?.regime_summary?.rows || []);
const chartRows = computed(() => props.payload?.charts || []);
const tone = (value) => ((Number(value) || 0) > 0.03 ? 'success' : (Number(value) || 0) < 0 ? 'danger' : 'warn');
const toneLabel = (value) => ((Number(value) || 0) > 0.03 ? 'strong' : (Number(value) || 0) < 0 ? 'weak' : 'mixed');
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
  grid-template-columns: repeat(4, minmax(0, 1fr));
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
