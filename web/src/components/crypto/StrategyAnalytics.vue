<template>
  <section class="crypto-analysis-card">
    <header class="card-head">
      <div>
        <p class="eyebrow">Strategy Analytics</p>
        <h3>Strategy & portfolio analytics / 策略分析</h3>
      </div>
      <div class="summary">
        <span class="pill">{{ strategies.length }} strategies</span>
        <span class="pill">{{ approvals.length }} approvals</span>
        <span class="pill">{{ orders.length }} orders</span>
        <span class="pill">{{ positions.length }} positions</span>
      </div>
    </header>

    <div class="content-grid">
      <div class="metrics-grid">
        <div class="metric">
          <span>Pending approvals</span>
          <strong>{{ pendingApprovals }}</strong>
        </div>
        <div class="metric">
          <span>Open orders</span>
          <strong>{{ openOrders }}</strong>
        </div>
        <div class="metric">
          <span>Active snapshots</span>
          <strong>{{ positions.length }}</strong>
        </div>
        <div class="metric">
          <span>Latest strategy</span>
          <strong>{{ latestStrategyLabel }}</strong>
        </div>
      </div>

      <div class="columns">
        <div class="column">
          <h4>Strategies</h4>
          <article v-for="item in visibleStrategies" :key="strategyKey(item)" class="item-card">
            <div class="item-head">
              <strong>{{ item.name }}</strong>
              <span class="pill muted">{{ item.version || 'v1' }}</span>
            </div>
            <p>{{ item.signal_spec?.family || item.family || '-' }} / {{ item.signal_spec?.portfolio_mode || item.portfolio_mode || '-' }}</p>
            <small>{{ item.code_path || 'No code path attached yet.' }}</small>
          </article>
        </div>

        <div class="column">
          <h4>Approvals</h4>
          <article v-for="item in visibleApprovals" :key="approvalKey(item)" class="item-card">
            <div class="item-head">
              <strong>{{ item.strategy_id || item.plan_id || item.approval_id }}</strong>
              <span class="status" :class="tone(item)">{{ item.status || 'unknown' }}</span>
            </div>
            <p>Mode {{ item.mode || '-' }}</p>
            <small>Plan {{ item.plan_id || '-' }}</small>
          </article>
        </div>
      </div>

      <div class="columns">
        <div class="column">
          <h4>Orders</h4>
          <article v-for="item in visibleOrders" :key="orderKey(item)" class="item-card">
            <div class="item-head">
              <strong>{{ item.symbol || item.order_id }}</strong>
              <span class="status" :class="tone(item)">{{ item.status || 'unknown' }}</span>
            </div>
            <p>{{ item.side || '-' }} {{ item.quantity || item.qty || '-' }} @ {{ item.price ?? '-' }}</p>
            <small>{{ item.order_type || item.mode || '-' }} | {{ item.venue_order_id || item.order_id }}</small>
          </article>
        </div>

        <div class="column">
          <h4>Positions</h4>
          <article v-for="item in visiblePositions" :key="positionKey(item)" class="item-card">
            <div class="item-head">
              <strong>{{ item.strategy_id || item.snapshot_id }}</strong>
              <span class="pill muted">{{ item.mode || 'paper' }}</span>
            </div>
            <p>{{ positionSummary(item) }}</p>
            <small>{{ item.ts || item.created_at || '-' }}</small>
          </article>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  strategies: {
    type: Array,
    default: () => [],
  },
  approvals: {
    type: Array,
    default: () => [],
  },
  orders: {
    type: Array,
    default: () => [],
  },
  positions: {
    type: Array,
    default: () => [],
  },
  limit: {
    type: Number,
    default: 4,
  },
});

const visibleStrategies = computed(() => props.strategies.slice(0, props.limit));
const visibleApprovals = computed(() => props.approvals.slice(0, props.limit));
const visibleOrders = computed(() => props.orders.slice(0, props.limit));
const visiblePositions = computed(() => props.positions.slice(0, props.limit));

const strategyKey = (item) => item?.strategy_id || `${item?.name || 'strategy'}-${item?.version || 'v1'}`;
const approvalKey = (item) => item?.approval_id || `${item?.plan_id || 'approval'}-${item?.status || 'unknown'}`;
const orderKey = (item) => item?.order_id || `${item?.symbol || 'order'}-${item?.created_at || item?.status || 'unknown'}`;
const positionKey = (item) => item?.snapshot_id || `${item?.strategy_id || 'position'}-${item?.ts || 'snapshot'}`;

const tone = (item) => {
  const status = String(item?.status || '').toLowerCase();
  if (['approved', 'filled', 'active'].includes(status)) return 'success';
  if (['pending', 'submitted', 'acknowledged', 'reconcile_pending'].includes(status)) return 'warn';
  if (['rejected', 'failed', 'canceled', 'expired'].includes(status)) return 'danger';
  return 'neutral';
};

const pendingApprovals = computed(() => props.approvals.filter((item) => String(item?.status || '').toLowerCase() === 'pending').length);
const openOrders = computed(() =>
  props.orders.filter((item) => !['filled', 'canceled', 'rejected', 'expired'].includes(String(item?.status || '').toLowerCase())).length,
);

const latestStrategyLabel = computed(() => visibleStrategies.value[0]?.name || visibleStrategies.value[0]?.strategy_id || '-');

const positionSummary = (item) => {
  const count = Array.isArray(item?.positions) ? item.positions.length : 0;
  return `${count} positions`;
};
</script>

<style scoped>
.crypto-analysis-card {
  display: grid;
  gap: 0.9rem;
}

.card-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0 0 0.15rem;
  color: #8a5b08;
  font-size: 0.78rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

h3 {
  margin: 0;
  color: #241f17;
  font-size: 1.05rem;
}

.summary {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.pill,
.status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  padding: 0.28rem 0.62rem;
  font-size: 0.8rem;
  font-weight: 700;
}

.pill {
  background: rgba(31, 47, 46, 0.08);
  color: #4f493d;
}

.pill.muted {
  background: rgba(255, 183, 3, 0.1);
  color: #6f520d;
}

.content-grid {
  display: grid;
  gap: 0.9rem;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.65rem;
}

.metric {
  border: 1px solid rgba(42, 30, 11, 0.12);
  border-radius: 0.95rem;
  padding: 0.72rem 0.82rem;
  background: rgba(255, 247, 235, 0.88);
  display: grid;
  gap: 0.2rem;
}

.metric span,
.item-head p,
.item-card small,
.empty-state p {
  margin: 0;
  color: #6b6254;
  font-size: 0.88rem;
}

.columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.8rem;
}

.column {
  display: grid;
  gap: 0.6rem;
}

h4 {
  margin: 0;
  color: #231b11;
}

.item-card {
  border: 1px solid rgba(42, 30, 11, 0.12);
  border-radius: 1rem;
  padding: 0.85rem;
  background: linear-gradient(180deg, rgba(255, 250, 242, 0.98), rgba(255, 255, 255, 0.98));
  display: grid;
  gap: 0.45rem;
}

.item-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
  align-items: flex-start;
}

.item-head strong {
  color: #231b11;
}

.status.success {
  background: rgba(46, 164, 79, 0.15);
  color: #1f6d38;
}

.status.warn {
  background: rgba(255, 183, 3, 0.18);
  color: #77500a;
}

.status.danger {
  background: rgba(214, 69, 59, 0.12);
  color: #8b2c24;
}

.status.neutral {
  background: rgba(31, 47, 46, 0.08);
  color: #4f493d;
}

.empty-state {
  border: 1px dashed rgba(42, 30, 11, 0.2);
  border-radius: 1rem;
  padding: 1rem;
  color: #665d4f;
}

.empty-state p {
  margin-top: 0.35rem;
}

@media (max-width: 900px) {
  .metrics-grid,
  .columns {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 640px) {
  .metrics-grid,
  .columns {
    grid-template-columns: 1fr;
  }
}
</style>
