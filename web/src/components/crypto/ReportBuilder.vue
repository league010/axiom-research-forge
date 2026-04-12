<template>
  <section class="report-builder">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Report Builder</p>
        <h3>Report Candidates and Artifact Ledger</h3>
      </div>
      <div class="summary">
        <span class="chip">{{ reportCount }} reports</span>
        <span class="chip">{{ artifactCount }} artifacts</span>
        <span class="chip">{{ candidateCount }} candidates</span>
      </div>
    </header>

    <div class="builder-grid">
      <div class="builder-panel">
        <h4>Report candidates</h4>
        <div v-if="!reportCandidates.length" class="empty-state">
          <strong>No candidates yet</strong>
          <span>{{ emptyLabel }}</span>
        </div>
        <article v-for="item in reportCandidates" :key="candidateKey(item)" class="report-item">
          <div class="item-head">
            <strong>{{ item.title }}</strong>
            <span class="chip muted">{{ item.kind }}</span>
          </div>
          <p>{{ item.summary }}</p>
          <small>{{ item.sourceId }}</small>
        </article>
      </div>

      <div class="builder-panel">
        <h4>Reports & artifacts</h4>
        <div v-if="!visibleReports.length && !visibleArtifacts.length" class="empty-state">
          <strong>Waiting for backend report endpoints</strong>
          <span>When `/reports` and `/artifacts` are available, they will appear here automatically.</span>
        </div>

        <article v-for="item in visibleReports" :key="reportKey(item)" class="report-item">
          <div class="item-head">
            <strong>{{ item.name || item.title || reportKey(item) }}</strong>
            <span class="status" :class="tone(item)">report</span>
          </div>
          <p>{{ item.description || item.summary || item.result_summary || '-' }}</p>
          <small>{{ item.owner_id || item.run_id || item.entity_id || '-' }}</small>
        </article>

        <article v-for="item in visibleArtifacts" :key="artifactKey(item)" class="report-item muted">
          <div class="item-head">
            <strong>{{ item.artifact_type || item.type || artifactKey(item) }}</strong>
            <span class="status neutral">artifact</span>
          </div>
          <p>{{ item.uri || item.path || item.checksum || '-' }}</p>
          <small>{{ item.owner_id || item.run_id || item.entity_id || '-' }}</small>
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
  limit: { type: Number, default: 6 },
  emptyLabel: { type: String, default: 'Reports and artifacts will populate from backend endpoints as they arrive.' },
});

const visibleReports = computed(() => props.reports.slice(0, props.limit));
const visibleArtifacts = computed(() => props.artifacts.slice(0, props.limit));

const candidateSources = computed(() => {
  const sources = [];
  for (const item of props.backtests.slice(0, 2)) {
    sources.push({
      kind: 'factor report',
      title: `Backtest ${item.strategy_id || item.backtest_id}`,
      summary: `Sharpe ${metric(item?.metrics?.sharpe)} | RankIC ${metric(item?.metrics?.rank_ic)} | Turnover ${metric(item?.metrics?.turnover)}`,
      sourceId: item.backtest_id || item.strategy_id || '-',
    });
  }
  for (const item of props.researchRuns.slice(0, 1)) {
    sources.push({
      kind: 'research run',
      title: item.name || item.research_run_id || 'Research run',
      summary: item.result_summary || item.failure_reason || item.current_step || 'ready for report generation',
      sourceId: item.research_run_id || item.trace_id || '-',
    });
  }
  for (const item of props.modelRuns.slice(0, 1)) {
    sources.push({
      kind: 'model report',
      title: item.name || item.model_run_id || 'Model run',
      summary: item.result_summary || item.failure_reason || item.current_step || 'ready for report generation',
      sourceId: item.model_run_id || item.trace_id || '-',
    });
  }
  for (const item of props.paperJobs.slice(0, 1)) {
    sources.push({
      kind: 'paper provenance',
      title: item.title || item.paper_job_id || 'Paper job',
      summary: item.metadata?.result_summary || item.failure_reason || item.current_step || 'ready for provenance review',
      sourceId: item.paper_job_id || item.trace_id || '-',
    });
  }
  return sources.slice(0, props.limit);
});

const reportCandidates = computed(() => candidateSources.value);
const reportCount = computed(() => props.reports.length);
const artifactCount = computed(() => props.artifacts.length);
const candidateCount = computed(() => reportCandidates.value.length);
const candidateKey = (item) => `${item.kind}-${item.sourceId}`;
const reportKey = (item) => item?.report_id || item?.id || item?.name || item?.title || JSON.stringify(item);
const artifactKey = (item) => item?.artifact_id || item?.uri || item?.checksum || JSON.stringify(item);

const metric = (value) => {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric.toFixed(4) : '-';
};

const tone = (item) => {
  const status = String(item?.status || item?.state || '').toLowerCase();
  if (['completed', 'succeeded', 'approved'].includes(status)) return 'success';
  if (['queued', 'pending', 'running', 'validated'].includes(status)) return 'warn';
  if (['failed', 'rejected', 'canceled', 'expired'].includes(status)) return 'danger';
  return 'neutral';
};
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
  background: rgba(15, 76, 92, 0.08);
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

.report-item.muted {
  background: var(--clinical-surface-container);
}

.report-item p,
.report-item small,
.empty-state span {
  margin: 0;
  color: var(--clinical-text-muted);
  font-size: 0.88rem;
}

.status.success { color: var(--clinical-success); }
.status.warn { color: var(--clinical-warning); }
.status.danger { color: var(--clinical-danger); }
.status.neutral { color: var(--clinical-text-muted); }

@media (max-width: 900px) {
  .builder-grid {
    grid-template-columns: 1fr;
  }
}
</style>
