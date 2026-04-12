<template>
  <section class="report-builder">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Report Builder</p>
        <h3>Context Summary / Diagnostics / Risk / Next</h3>
      </div>
      <div class="summary">
        <span class="chip">{{ reportCount }} reports</span>
        <span class="chip">{{ artifactCount }} artifacts</span>
      </div>
    </header>

    <div class="builder-grid">
      <div class="builder-panel">
        <h4>Draft sections</h4>
        <article v-for="section in draftSections" :key="section.title" class="report-item">
          <div class="item-head">
            <strong>{{ section.title }}</strong>
            <span class="chip muted">{{ section.kind }}</span>
          </div>
          <p>{{ section.summary }}</p>
        </article>
        <div v-if="!draftSections.length" class="empty-state">
          <strong>No report draft</strong>
          <span>Select an analysis context to generate structured report candidates.</span>
        </div>
      </div>

      <div class="builder-panel">
        <h4>Reports & artifacts</h4>
        <article v-for="item in visibleReports" :key="reportKey(item)" class="report-item">
          <div class="item-head">
            <strong>{{ item.name || item.title || reportKey(item) }}</strong>
            <span class="status success">report</span>
          </div>
          <p>{{ item.description || item.summary || item.result_summary || '-' }}</p>
        </article>
        <article v-for="item in visibleArtifacts" :key="artifactKey(item)" class="report-item muted">
          <div class="item-head">
            <strong>{{ item.artifact_type || item.type || artifactKey(item) }}</strong>
            <span class="status neutral">artifact</span>
          </div>
          <p>{{ item.uri || item.path || item.checksum || '-' }}</p>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  reports: { type: Array, default: () => [] },
  artifacts: { type: Array, default: () => [] },
  backtests: { type: Array, default: () => [] },
  researchRuns: { type: Array, default: () => [] },
  modelRuns: { type: Array, default: () => [] },
  paperJobs: { type: Array, default: () => [] },
  context: { type: Object, default: () => null },
  payloads: { type: Object, default: () => ({}) },
  limit: { type: Number, default: 6 },
});

const visibleReports = computed(() => props.reports.slice(0, props.limit));
const visibleArtifacts = computed(() => props.artifacts.slice(0, props.limit));
const reportCount = computed(() => props.reports.length);
const artifactCount = computed(() => props.artifacts.length);

const reportKey = (item) => item?.report_id || item?.id || item?.name || item?.title || JSON.stringify(item);
const artifactKey = (item) => item?.artifact_id || item?.uri || item?.checksum || JSON.stringify(item);

const payloadForContext = computed(() => {
  const contextType = props.context?.type;
  if (contextType === 'research_run' || contextType === 'backtest') return props.payloads?.factor || {};
  if (contextType === 'model_run') return props.payloads?.model || {};
  if (contextType === 'strategy') return props.payloads?.strategy || {};
  if (contextType === 'execution_plan') return props.payloads?.execution || {};
  return props.payloads?.statistical || {};
});

const draftSections = computed(() => {
  if (!props.context) return [];
  const payload = payloadForContext.value || {};
  const assistant = payload.assistant_summary || {};
  return [
    {
      title: 'Summary',
      kind: 'summary',
      summary:
        assistant.conclusion_detail
        || (payload.summary_cards || []).map((item) => `${item.label}: ${item.value ?? '-'}`).slice(0, 4).join(' | ')
        || 'No summary cards yet.',
    },
    {
      title: 'Diagnostics',
      kind: 'diagnostic',
      summary:
        assistant.suspicion_detail
        || (payload.insights || []).slice(0, 3).join(' | ')
        || 'No diagnostic insight yet.',
    },
    {
      title: 'Risk / Caveat',
      kind: 'risk',
      summary:
        assistant.risk_detail
        || (payload.warnings || []).slice(0, 3).join(' | ')
        || 'No explicit caveat yet.',
    },
    {
      title: 'Next Action',
      kind: 'next',
      summary:
        assistant.next_step_detail
        || (payload.next_actions || []).slice(0, 3).join(' | ')
        || 'No next step available.',
    },
  ];
});
</script>

<style scoped>
.report-builder,
.summary,
.builder-grid {
  display: grid;
  gap: 0.9rem;
}

.panel-head,
.item-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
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

h3,
h4 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.summary {
  display: flex;
  gap: 0.45rem;
  flex-wrap: wrap;
}

.chip,
.status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.55rem;
  border-radius: var(--clinical-radius-sm);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
}

.chip.muted {
  background: color-mix(in srgb, var(--clinical-warning) 10%, var(--clinical-surface-container));
}

.builder-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.8rem;
}

.builder-panel {
  display: grid;
  gap: 0.65rem;
  padding: 0.9rem;
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
}

.report-item,
.empty-state {
  display: grid;
  gap: 0.45rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.report-item p,
.empty-state span {
  margin: 0;
  color: var(--clinical-text-muted);
}

.report-item.muted {
  background: var(--clinical-surface-container);
}

@media (max-width: 900px) {
  .builder-grid {
    grid-template-columns: 1fr;
  }
}
</style>
