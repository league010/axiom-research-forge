<template>
  <section class="crypto-timeline">
    <header class="timeline-head">
      <div>
        <p class="eyebrow">{{ subtitle }}</p>
        <h3>{{ title }}</h3>
      </div>
      <div class="summary">
        <span class="pill">{{ visibleItems.length }} runs</span>
        <span class="pill">{{ eventCount }} events</span>
        <span class="pill">{{ artifactCount }} artifacts</span>
        <span class="pill">{{ reportCount }} reports</span>
      </div>
    </header>

    <div v-if="!visibleItems.length" class="empty-state">
      <strong>No run records</strong>
      <p>{{ emptyLabel }}</p>
    </div>

    <div v-else class="timeline-list">
      <article v-for="item in visibleItems" :key="itemKey(item)" class="timeline-item">
        <div class="timeline-item-head">
          <div>
            <strong>{{ itemTitle(item) }}</strong>
            <p>{{ itemSubtitle(item) }}</p>
          </div>
          <span class="status" :class="tone(item)">
            {{ item.status || item.state || 'unknown' }}
          </span>
        </div>

        <div class="meta-grid">
          <span v-if="item.dataset_id" :title="item.dataset_id">Dataset <b class="id-pill">{{ item.dataset_id }}</b></span>
          <span v-if="item.current_loop !== undefined || item.loop_n !== undefined">Loop {{ item.current_loop ?? item.loop_n ?? '-' }}</span>
          <span v-if="item.current_step">Step {{ item.current_step }}</span>
          <span v-if="item.trace_id" class="mono" :title="item.trace_id">Trace <b class="id-pill">{{ item.trace_id }}</b></span>
          <span v-if="item.updated_at" class="mono">Updated {{ formatTime(item.updated_at) }}</span>
          <span v-if="item.created_at" class="mono">Created {{ formatTime(item.created_at) }}</span>
        </div>

        <p v-if="summaryText(item)" class="summary-text">{{ summaryText(item) }}</p>

        <div class="counts">
          <span v-if="artifactIndex[itemKey(item)]?.length">Artifacts {{ artifactIndex[itemKey(item)].length }}</span>
          <span v-if="reportIndex[itemKey(item)]?.length">Reports {{ reportIndex[itemKey(item)].length }}</span>
          <span v-if="eventIndex[itemKey(item)]?.length">Events {{ eventIndex[itemKey(item)].length }}</span>
        </div>

        <div v-if="eventIndex[itemKey(item)]?.length" class="event-strip">
          <span v-for="event in eventIndex[itemKey(item)].slice(0, 4)" :key="eventKey(event)" class="event-chip">
            {{ event.event_type || event.type || 'event' }}
          </span>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  title: { type: String, default: 'Run Timeline' },
  subtitle: { type: String, default: 'Latest research and execution trail' },
  items: { type: Array, default: () => [] },
  events: { type: Array, default: () => [] },
  artifacts: { type: Array, default: () => [] },
  reports: { type: Array, default: () => [] },
  emptyLabel: { type: String, default: 'Waiting for backend run records.' },
  limit: { type: Number, default: 6 },
});

const visibleItems = computed(() => props.items.slice(0, props.limit));
const itemKey = (item) => item?.research_run_id || item?.model_run_id || item?.paper_job_id || item?.task_id || item?.plan_id || item?.id || item?.trace_id || JSON.stringify(item);
const titleFor = (item) => item?.name || item?.title || item?.paper_title || itemKey(item);
const subtitleFor = (item) => item?.dataset_id || item?.target_type || item?.mode || item?.family || item?.metadata?.command || item?.metadata?.source_type || '';
const summaryFor = (item) => item?.result_summary || item?.failure_reason || item?.metadata?.result_summary || item?.metadata?.note || '';

const tone = (item) => {
  const status = String(item?.status || item?.state || '').toLowerCase();
  if (['succeeded', 'completed', 'approved', 'filled'].includes(status)) return 'success';
  if (['running', 'queued', 'pending', 'validated', 'leased'].includes(status)) return 'warn';
  if (['failed', 'rejected', 'canceled', 'expired', 'rate_limited'].includes(status)) return 'danger';
  return 'neutral';
};

const formatTime = (value) => {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toISOString().replace('T', ' ').slice(0, 19);
};

const eventKey = (event) => event?.event_id || `${event?.entity_id || event?.owner_id || 'event'}-${event?.occurred_at || event?.created_at || event?.event_type || 'x'}`;

const eventIndex = computed(() => {
  const index = {};
  for (const event of props.events) {
    const key = String(event?.entity_id || event?.owner_id || event?.task_id || event?.run_id || event?.parent_id || '');
    if (!key) continue;
    if (!index[key]) index[key] = [];
    index[key].push(event);
  }
  return index;
});

const artifactIndex = computed(() => {
  const index = {};
  for (const artifact of props.artifacts) {
    const key = String(artifact?.owner_id || artifact?.entity_id || artifact?.run_id || artifact?.task_id || '');
    if (!key) continue;
    if (!index[key]) index[key] = [];
    index[key].push(artifact);
  }
  return index;
});

const reportIndex = computed(() => {
  const index = {};
  for (const report of props.reports) {
    const key = String(report?.owner_id || report?.entity_id || report?.run_id || report?.task_id || '');
    if (!key) continue;
    if (!index[key]) index[key] = [];
    index[key].push(report);
  }
  return index;
});

const eventCount = computed(() => props.events.length);
const artifactCount = computed(() => props.artifacts.length);
const reportCount = computed(() => props.reports.length);
const itemTitle = (item) => titleFor(item);
const itemSubtitle = (item) => subtitleFor(item);
const summaryText = (item) => summaryFor(item);
</script>

<style scoped>
.crypto-timeline,.timeline-list { display: grid; gap: 0.55rem; }

.timeline-head,
.timeline-item-head,
.summary,
.counts,
.event-strip {
  display: flex;
  justify-content: space-between;
  gap: 0.6rem;
  align-items: flex-start;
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
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.pill,
.status,
.event-chip,
.meta-grid span,
.counts span {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.55rem;
  border-radius: var(--clinical-radius-sm);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.pill,
.meta-grid span,
.counts span {
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
}

.timeline-item,
.empty-state {
  display: grid;
  gap: 0.42rem;
  padding: 0.62rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.timeline-item-head strong {
  color: var(--clinical-text);
}

.timeline-item-head p,
.summary-text,
.empty-state p {
  margin: 0;
  color: var(--clinical-text-muted);
  line-height: 1.35;
  font-size: 0.8rem;
}

.meta-grid {
  display: flex;
  gap: 0.45rem 0.6rem;
  flex-wrap: wrap;
}

.status.success {
  background: rgba(16, 185, 129, 0.14);
  color: var(--clinical-success);
}

.status.warn {
  background: rgba(245, 158, 11, 0.16);
  color: var(--clinical-warning);
}

.status.danger {
  background: rgba(239, 68, 68, 0.12);
  color: var(--clinical-danger);
}

.status.neutral {
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
}

.event-chip {
  background: rgba(15, 76, 92, 0.08);
  color: var(--clinical-primary);
}

.mono {
  font-family: "JetBrains Mono", monospace;
}
</style>
