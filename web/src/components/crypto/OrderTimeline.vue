<template>
  <section class="timeline-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Order Timeline</p>
        <h3>Orders and Position Snapshots</h3>
      </div>
      <span class="chip">{{ orders.length }} orders</span>
    </header>

    <div v-if="!orders.length && !positions.length" class="empty-state">
      <strong>No orders or positions</strong>
      <span>Orders and reconciled positions will appear after approvals execute.</span>
    </div>

    <div class="timeline-list">
      <article v-for="order in orders.slice(0, limit)" :key="order.order_id" class="timeline-item">
        <div class="top-line">
          <strong>{{ order.symbol || order.instrument_id || order.order_id }}</strong>
          <span :class="['status', tone(order.status)]">{{ order.status || 'unknown' }}</span>
        </div>
        <p>{{ order.side || '-' }} {{ order.quantity || order.qty || '-' }} @ {{ order.price ?? '-' }}</p>
        <small>{{ order.mode || '-' }} | {{ order.order_type || '-' }} | {{ order.venue_order_id || order.order_id }}</small>
        <button class="ghost compact" @click="$emit('cancel', order.order_id)">Cancel</button>
      </article>

      <article v-for="position in positions.slice(0, positionLimit)" :key="position.snapshot_id" class="timeline-item muted">
        <div class="top-line">
          <strong>{{ position.strategy_id || position.snapshot_id }}</strong>
          <span class="status neutral">{{ position.mode || '-' }}</span>
        </div>
        <p>{{ position.positions?.length || 0 }} positions</p>
        <small>{{ position.ts || position.created_at || '-' }}</small>
      </article>
    </div>
  </section>
</template>

<script setup>
defineProps({
  orders: { type: Array, default: () => [] },
  positions: { type: Array, default: () => [] },
  limit: { type: Number, default: 8 },
  positionLimit: { type: Number, default: 4 },
});

defineEmits(['cancel']);

const tone = (status) => {
  const value = String(status || '').toLowerCase();
  if (['filled', 'approved'].includes(value)) return 'success';
  if (['submitted', 'acknowledged', 'partially_filled', 'cancel_requested', 'created'].includes(value)) return 'warn';
  if (['rejected', 'failed', 'canceled', 'expired'].includes(value)) return 'danger';
  return 'neutral';
};
</script>

<style scoped>
.timeline-panel,
.timeline-list {
  display: grid;
  gap: 0.8rem;
}

.panel-head,
.top-line {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0 0 0.15rem;
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--clinical-text-muted);
}

h3,
p {
  margin: 0;
}

h3 {
  font-family: "Public Sans", sans-serif;
  font-size: 0.95rem;
  font-weight: 900;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.chip,
.status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.55rem;
  border-radius: var(--clinical-radius-sm);
  background: var(--clinical-surface-container);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.timeline-item,
.empty-state {
  display: grid;
  gap: 0.35rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.timeline-item.muted {
  background: var(--clinical-surface-container);
}

.timeline-item p,
.timeline-item small,
.empty-state span {
  color: var(--clinical-text-muted);
}

.success { color: var(--clinical-success); }
.warn { color: var(--clinical-warning); }
.danger { color: var(--clinical-danger); }
.neutral { color: var(--clinical-text-muted); }

button.ghost.compact {
  width: fit-content;
  border: 1px solid var(--clinical-ghost-border);
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  border-radius: var(--clinical-radius-sm);
  padding: 0.4rem 0.75rem;
  font-family: "Public Sans", sans-serif;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
</style>
