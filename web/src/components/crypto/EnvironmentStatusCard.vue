<template>
  <div class="status-card" :class="status">
    <div class="status-head">
      <strong>{{ title }}</strong>
      <span class="badge">{{ status || 'unknown' }}</span>
    </div>
    <p>{{ detail || 'No additional detail.' }}</p>
  </div>
</template>

<script setup>
defineProps({
  title: { type: String, required: true },
  status: { type: String, default: 'unknown' },
  detail: { type: String, default: '' },
});
</script>

<style scoped>
.status-card {
  display: grid;
  gap: 0.45rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
  border: 1px solid transparent;
}

.status-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.6rem;
  flex-wrap: wrap;
}

.badge {
  width: max-content;
  border-radius: var(--clinical-radius-sm);
  padding: 0.2rem 0.55rem;
  background: var(--clinical-surface-container);
  font-weight: 800;
  font-size: 0.68rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.status-card strong {
  color: var(--clinical-text);
}

.status-card p {
  margin: 0;
  color: var(--clinical-text-muted);
  line-height: 1.5;
}

.ok {
  border-color: rgba(16, 185, 129, 0.24);
}

.failed,
.blocked {
  border-color: rgba(239, 68, 68, 0.24);
}

.skipped {
  border-color: rgba(245, 158, 11, 0.24);
}
</style>
