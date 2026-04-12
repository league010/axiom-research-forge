<template>
  <section class="risk-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Risk and Kill Switch</p>
        <h3>Gate Status and Risk Events</h3>
      </div>
      <div class="head-actions">
        <button class="ghost" @click="$emit('set-kill-switch', 'manual_hold')">Hold</button>
        <button class="ghost" @click="$emit('set-kill-switch', 'inactive')">Inactive</button>
      </div>
    </header>

    <div v-if="!events.length" class="empty-state">
      <strong>No risk events</strong>
      <span>Risk and kill-switch transitions will appear here.</span>
    </div>

    <article
      v-for="event in events.slice(0, limit)"
      :key="event.risk_event_id || event.event_id || event.created_at"
      class="risk-item"
    >
      <div class="top-line">
        <strong>{{ event.event_type || 'risk_event' }}</strong>
        <span class="risk-badge">{{ event.payload?.status || event.status || '-' }}</span>
      </div>
      <p>{{ event.payload?.reason || event.reason || '-' }}</p>
      <small>{{ event.created_at || event.occurred_at || '-' }}</small>
    </article>
  </section>
</template>

<script setup>
defineProps({ events: { type: Array, default: () => [] }, limit: { type: Number, default: 8 } });
defineEmits(['set-kill-switch']);
</script>

<style scoped>
.risk-panel,
.risk-item {
  display: grid;
  gap: 0.8rem;
}

.panel-head,
.top-line,
.head-actions {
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

.risk-item,
.empty-state {
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.risk-item strong {
  color: var(--clinical-text);
}

.risk-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.55rem;
  background: var(--clinical-surface-container);
  border-radius: var(--clinical-radius-sm);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--clinical-text-muted);
}

.risk-item p,
.risk-item small,
.empty-state span {
  color: var(--clinical-text-muted);
}

button.ghost {
  border: 1px solid var(--clinical-ghost-border);
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  border-radius: var(--clinical-radius-sm);
  padding: 0.45rem 0.75rem;
  font-family: "Public Sans", sans-serif;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
</style>
