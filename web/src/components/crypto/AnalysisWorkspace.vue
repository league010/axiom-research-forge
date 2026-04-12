<template>
  <section class="analysis-cockpit">
    <div class="column diagnostics">
      <section class="cockpit-panel">
        <header class="panel-header">
          <div>
            <p class="eyebrow">Diagnostics</p>
            <h2>Factor / Model / Statistical Signals</h2>
          </div>
          <span class="chip">{{ backtests.length }} backtests</span>
        </header>
        <div class="panel-stack">
          <FactorDiagnostics
            :backtests="backtests"
            :limit="6"
            empty-label="Backtest diagnostics will appear after the backend returns real factor output."
          />
          <ModelDiagnostics
            :runs="modelRuns"
            :artifacts="modelArtifacts"
            :reports="modelReports"
            :limit="6"
            empty-label="Model diagnostics will appear after the backend returns real model output."
          />
          <StatisticalDiagnostics :payload="statisticalPayload" />
        </div>
      </section>
    </div>

    <div class="column analytics">
      <section class="cockpit-panel">
        <header class="panel-header">
          <div>
            <p class="eyebrow">Decision Cockpit</p>
            <h2>Strategy / Trade Quality / Regime / Provenance</h2>
          </div>
          <span class="chip">{{ analysisReports.length }} reports</span>
        </header>
        <div class="panel-stack">
          <StrategyAnalytics
            :strategies="strategies"
            :approvals="approvals"
            :orders="orders"
            :positions="positions"
            :limit="4"
          />
          <div class="dual-panel">
            <TradeQuality :orders="orders" :positions="positions" :artifacts="analysisArtifacts" />
            <RegimeLab :datasets="datasets" :backtests="backtests" :artifacts="analysisArtifacts" />
          </div>
          <ProvenanceViewer :paper-jobs="paperJobs" />
        </div>
      </section>
    </div>

    <aside class="column intelligence">
      <section class="cockpit-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Decision Layer</p>
            <h3>Comparisons and Notes</h3>
          </div>
        </header>
        <div class="panel-stack">
          <ComparisonStudio :comparisons="comparisons" @create-comparison="$emit('create-comparison', $event)" />
          <DecisionNotebook
            :memos="memos"
            @create-memo="$emit('create-memo', $event)"
            @create-review="$emit('create-review', $event)"
            @shortlist="$emit('shortlist', $event)"
            @create-session="$emit('create-session', $event)"
          />
        </div>
      </section>

      <section class="cockpit-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Artifact Ledger</p>
            <h3>Recent Artifacts</h3>
          </div>
        </header>
        <div v-if="!analysisArtifacts.length" class="empty-state">
          <strong>No artifacts yet</strong>
          <span>Artifacts appear after run completion and report generation.</span>
        </div>
        <div v-else class="ledger-list">
          <article
            v-for="item in analysisArtifacts.slice(0, 6)"
            :key="item.artifact_id || item.uri || item.checksum"
            class="ledger-item"
          >
            <strong>{{ item.artifact_type || item.type || 'artifact' }}</strong>
            <span>{{ item.owner_id || item.entity_id || '-' }}</span>
            <small>{{ item.uri || item.path || item.checksum || '-' }}</small>
          </article>
        </div>
      </section>

      <section class="cockpit-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Reporting</p>
            <h3>Recent Reports</h3>
          </div>
        </header>
        <div v-if="!analysisReports.length" class="empty-state">
          <strong>No reports yet</strong>
          <span>Reports will populate after analysis and execution cycles.</span>
        </div>
        <div v-else class="ledger-list">
          <article
            v-for="item in analysisReports.slice(0, 6)"
            :key="item.report_id || item.id || item.title || item.name"
            class="ledger-item"
          >
            <strong>{{ item.name || item.title || item.report_id || item.id }}</strong>
            <span>{{ item.owner_id || item.entity_id || '-' }}</span>
            <small>{{ item.description || item.summary || item.result_summary || '-' }}</small>
          </article>
        </div>
      </section>

      <section class="cockpit-panel">
        <ReportBuilder
          :reports="analysisReports"
          :artifacts="analysisArtifacts"
          :backtests="backtests"
          :research-runs="researchRuns"
          :model-runs="modelRuns"
          :paper-jobs="paperJobs"
          :limit="6"
        />
      </section>
    </aside>
  </section>
</template>

<script setup>
import ComparisonStudio from './ComparisonStudio.vue';
import DecisionNotebook from './DecisionNotebook.vue';
import FactorDiagnostics from './FactorDiagnostics.vue';
import ModelDiagnostics from './ModelDiagnostics.vue';
import ProvenanceViewer from './ProvenanceViewer.vue';
import RegimeLab from './RegimeLab.vue';
import ReportBuilder from './ReportBuilder.vue';
import StrategyAnalytics from './StrategyAnalytics.vue';
import StatisticalDiagnostics from './StatisticalDiagnostics.vue';
import TradeQuality from './TradeQuality.vue';

defineProps({
  backtests: { type: Array, default: () => [] },
  modelRuns: { type: Array, default: () => [] },
  modelArtifacts: { type: Array, default: () => [] },
  modelReports: { type: Array, default: () => [] },
  strategies: { type: Array, default: () => [] },
  approvals: { type: Array, default: () => [] },
  orders: { type: Array, default: () => [] },
  positions: { type: Array, default: () => [] },
  datasets: { type: Array, default: () => [] },
  paperJobs: { type: Array, default: () => [] },
  comparisons: { type: Array, default: () => [] },
  memos: { type: Array, default: () => [] },
  analysisArtifacts: { type: Array, default: () => [] },
  analysisReports: { type: Array, default: () => [] },
  researchRuns: { type: Array, default: () => [] },
  statisticalPayload: { type: Object, default: () => ({ status: 'insufficient_data' }) },
});

defineEmits(['create-comparison', 'create-memo', 'create-review', 'shortlist', 'create-session']);
</script>

<style scoped>
.analysis-cockpit {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr) minmax(22rem, 0.8fr);
  gap: 1rem;
  align-items: start;
}

.column,
.panel-stack,
.ledger-list {
  display: grid;
  gap: 1rem;
}

.cockpit-panel {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: 1rem;
  display: grid;
  gap: 1rem;
}

.panel-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.panel-header h2,
.panel-header h3 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  font-size: 0.95rem;
  font-weight: 900;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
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

.chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.55rem;
  background: var(--clinical-surface-lowest);
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius-sm);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--clinical-text-muted);
}

.dual-panel {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.8rem;
}

.ledger-item,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.ledger-item strong {
  color: var(--clinical-text);
}

.ledger-item span,
.ledger-item small,
.empty-state span {
  color: var(--clinical-text-muted);
}

@media (max-width: 1320px) {
  .analysis-cockpit {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 900px) {
  .dual-panel {
    grid-template-columns: 1fr;
  }
}
</style>
