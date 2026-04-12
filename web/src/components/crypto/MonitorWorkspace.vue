<template>
  <section class="monitor-console">
    <section class="control-strip">
      <div class="strip-meta">
        <div class="stat-block">
          <span class="eyebrow">Operational Status</span>
          <strong>NOMINAL</strong>
        </div>
        <div class="stat-block">
          <span class="eyebrow">Active loops</span>
          <strong class="mono">{{ researchRuns.length + modelRuns.length + paperJobs.length }}</strong>
        </div>
        <div class="stat-block">
          <span class="eyebrow">Tasks</span>
          <strong class="mono">{{ tasks.length }}</strong>
        </div>
        <div class="stat-block">
          <span class="eyebrow">Workers</span>
          <strong class="mono">{{ workers.length }}</strong>
        </div>
      </div>
      <div class="strip-actions">
        <button @click="$emit('refresh')">Refresh Timeline</button>
      </div>
    </section>

    <div class="console-grid">
      <div class="timeline-column">
        <RunTimeline
          title="Research"
          subtitle="Factor research trail"
          :items="researchRuns"
          :events="researchSidecar.events"
          :artifacts="researchSidecar.artifacts"
          :reports="researchSidecar.reports"
          :limit="6"
        />
      </div>

      <div class="timeline-column">
        <RunTimeline
          title="Model"
          subtitle="Model experiment trail"
          :items="modelRuns"
          :events="modelSidecar.events"
          :artifacts="modelSidecar.artifacts"
          :reports="modelSidecar.reports"
          :limit="6"
        />
      </div>

      <div class="timeline-column">
        <RunTimeline
          title="Paper"
          subtitle="Paper extraction trail"
          :items="paperJobs"
          :events="paperSidecar.events"
          :artifacts="paperSidecar.artifacts"
          :reports="paperSidecar.reports"
          :limit="6"
        />
      </div>

      <aside class="ops-rail">
        <section class="ops-panel">
          <header class="panel-head">
            <div>
              <p class="eyebrow">Task Control</p>
              <h3>Retry / Resume Queue</h3>
            </div>
          </header>
          <TaskTimeline :tasks="tasks" :limit="6" @retry="$emit('retry-task', $event)" @resume="$emit('resume-task', $event)" />
        </section>

        <section class="ops-panel">
          <header class="panel-head">
            <div>
              <p class="eyebrow">Worker Heartbeat</p>
              <h3>Runtime Actors</h3>
            </div>
          </header>
          <div v-if="!workers.length" class="empty-state">
            <strong>No worker heartbeat</strong>
            <span>Worker heartbeats will appear once queue workers report status.</span>
          </div>
          <div v-else class="worker-list">
            <article v-for="worker in workers" :key="worker.worker_name || worker.id || worker.timestamp" class="worker-card">
              <strong>{{ worker.worker_name || worker.id || 'worker' }}</strong>
              <small>queue {{ worker.queue_depth ?? '-' }}</small>
              <small class="mono">{{ formatDateTime(worker.timestamp) }}</small>
            </article>
          </div>
        </section>
      </aside>
    </div>
  </section>
</template>

<script setup>
import RunTimeline from './RunTimeline.vue';
import TaskTimeline from './TaskTimeline.vue';

defineProps({
  researchRuns: { type: Array, default: () => [] },
  modelRuns: { type: Array, default: () => [] },
  paperJobs: { type: Array, default: () => [] },
  researchSidecar: { type: Object, required: true },
  modelSidecar: { type: Object, required: true },
  paperSidecar: { type: Object, required: true },
  tasks: { type: Array, default: () => [] },
  workers: { type: Array, default: () => [] },
  formatDateTime: { type: Function, required: true },
});

defineEmits(['refresh', 'retry-task', 'resume-task']);
</script>

<style scoped>
.monitor-console,
.timeline-column,
.ops-rail,
.worker-list {
  display: grid;
  gap: 1rem;
}

.control-strip,
.ops-panel {
  display: grid;
  gap: 1rem;
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: 1rem;
}

.control-strip {
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
}

.strip-meta {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.75rem;
}

.stat-block {
  display: grid;
  gap: 0.2rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.stat-block strong,
.mono {
  font-family: "JetBrains Mono", monospace;
  color: var(--clinical-primary);
}

.console-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr)) minmax(22rem, 0.9fr);
  gap: 1rem;
  align-items: start;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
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

h3 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  font-size: 0.95rem;
  font-weight: 900;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.worker-card,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.worker-card small,
.empty-state span {
  color: var(--clinical-text-muted);
}

button {
  border: 0;
  cursor: pointer;
  border-radius: var(--clinical-radius-sm);
  background: linear-gradient(180deg, var(--clinical-primary), var(--clinical-primary-soft));
  color: #fff;
  font-family: "Public Sans", sans-serif;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  padding: 0.72rem 0.95rem;
}

@media (max-width: 1480px) {
  .console-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 960px) {
  .control-strip,
  .strip-meta {
    grid-template-columns: 1fr;
  }
}
</style>
