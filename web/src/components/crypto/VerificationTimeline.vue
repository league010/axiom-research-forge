<template>
  <div class="verification">
    <article v-for="step in steps" :key="step.name" class="step" :class="step.status">
      <div class="step-head">
        <strong>{{ step.name }}</strong>
        <span class="step-badge">{{ step.status }}</span>
      </div>
      <p>{{ step.error || step.issue || step.reason || step.suggestion || step.stdout || '-' }}</p>
      <small>{{ step.duration_ms != null ? `${step.duration_ms} ms` : '' }}</small>
    </article>
    <div v-if="!steps.length" class="empty-state">
      <strong>No verification run yet</strong>
      <span>Trigger a verification pass to populate the timeline.</span>
    </div>
  </div>
</template>

<script setup>
defineProps({ steps: { type: Array, default: () => [] } });
</script>

<style scoped>
.verification {
  display: grid;
  gap: 0.6rem;
}

.step,
.empty-state {
  padding: 0.8rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
  border: 1px solid transparent;
}

.step-head {
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.step-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.2rem 0.55rem;
  background: var(--clinical-surface-container);
  border-radius: var(--clinical-radius-sm);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--clinical-text-muted);
}

.step.ok {
  border-color: rgba(16, 185, 129, 0.24);
}

.step.failed,
.step.blocked {
  border-color: rgba(239, 68, 68, 0.24);
}

.step.skipped {
  border-color: rgba(245, 158, 11, 0.24);
}

.step p,
.step small,
.empty-state span {
  margin: 0.3rem 0 0;
  color: var(--clinical-text-muted);
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
