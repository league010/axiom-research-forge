<template>
  <section class="task-timeline">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Task Timeline</p>
        <h3>Task Queue and Recovery Controls</h3>
      </div>
      <span class="pill">{{ tasks.length }} tasks</span>
    </header>
    <div v-if="!tasks.length" class="empty-state">
      <strong>No tasks</strong>
      <span>Queued and completed tasks will appear here.</span>
    </div>
    <article v-for="task in tasks.slice(0, limit)" :key="task.task_id" class="task-item">
      <div class="top-line">
        <strong>{{ task.task_type }}</strong>
        <span :class="['status', tone(task.status)]">{{ task.status || 'unknown' }}</span>
      </div>
      <p>{{ task.owner_type || '-' }} {{ task.owner_id || '' }}</p>
      <small class="mono">attempt {{ task.attempt ?? 0 }} / {{ task.max_attempts ?? '-' }} | trace {{ task.trace_id || '-' }}</small>
      <div class="actions">
        <button class="ghost" @click="$emit('retry', task.task_id)">Retry</button>
        <button class="ghost" @click="$emit('resume', task.task_id)">Resume</button>
      </div>
    </article>
  </section>
</template>

<script setup>
defineProps({ tasks: { type: Array, default: () => [] }, limit: { type: Number, default: 8 } });
defineEmits(['retry', 'resume']);

const tone = (status) => {
  const value = String(status || '').toLowerCase();
  if (['completed', 'succeeded'].includes(value)) return 'success';
  if (['queued', 'running', 'leased', 'retry_waiting'].includes(value)) return 'warn';
  if (['failed', 'rate_limited', 'canceled'].includes(value)) return 'danger';
  return 'neutral';
};
</script>

<style scoped>
.task-timeline {
  display: grid;
  gap: 0.7rem;
}

.panel-head,
.top-line,
.actions {
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0;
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
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.task-item,
.empty-state {
  display: grid;
  gap: 0.35rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.task-item p,
.task-item small,
.empty-state span {
  color: var(--clinical-text-muted);
}

.pill,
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

.success { color: var(--clinical-success); }
.warn { color: var(--clinical-warning); }
.danger { color: var(--clinical-danger); }
.neutral { color: var(--clinical-text-muted); }

.mono {
  font-family: "JetBrains Mono", monospace;
}

button.ghost {
  border: 1px solid var(--clinical-ghost-border);
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  border-radius: var(--clinical-radius-sm);
  padding: 0.4rem 0.7rem;
  font-family: "Public Sans", sans-serif;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
</style>
