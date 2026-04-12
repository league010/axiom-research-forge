<template>
  <section class="paper-studio">
    <div class="main-lane">
      <section class="intake-panel">
        <header class="panel-head">
          <div>
            <p class="eyebrow">Paper Studio</p>
            <h2>Scientific Intake, Extraction Intent, and Proposal Pipeline</h2>
          </div>
          <button :disabled="loading.paper" @click="$emit('create-paper-job')">
            {{ loading.paper ? 'Creating...' : 'Create Paper Job' }}
          </button>
        </header>

        <div class="pipeline-grid">
          <article class="pipeline-card">
            <span class="stage-label">01 / Source</span>
            <strong>{{ paperForm.title || 'Untitled source' }}</strong>
            <label>Title<input v-model="paperForm.title" placeholder="Paper or report name" /></label>
            <label>Source type<select v-model="paperForm.source_type"><option value="url">URL / arXiv</option><option value="pdf">PDF path</option></select></label>
          </article>

          <article class="pipeline-card">
            <span class="stage-label">02 / Intake</span>
            <strong>Source Authority</strong>
            <label>Source<input v-model="paperForm.source" placeholder="https://arxiv.org/abs/..." class="mono" /></label>
            <small>Preserve provenance from URL or local PDF path.</small>
          </article>

          <article class="pipeline-card">
            <span class="stage-label">03 / Target</span>
            <strong>Extraction Intent</strong>
            <label>Target<select v-model="paperForm.target"><option value="factor">factor</option><option value="model">model</option><option value="both">both</option></select></label>
            <label>Dataset<select v-model="paperForm.dataset_id"><option value="">Optional</option><option v-for="d in datasets" :key="d.dataset_id" :value="d.dataset_id">{{ d.name || d.dataset_id }}</option></select></label>
          </article>

          <article class="pipeline-card">
            <span class="stage-label">04 / Budget</span>
            <strong>Execution Parameters</strong>
            <label>Budget<select v-model="paperForm.budget_mode"><option value="low">low</option><option value="balanced">balanced</option><option value="full">full</option></select></label>
            <small>Paper extraction stays aligned with current crypto research routing.</small>
          </article>
        </div>

        <textarea v-model="paperForm.note" rows="5" placeholder="Summarize the paper, formulas to extract, or explain the proposal goal." />

        <div class="validation-strip" :class="{ ok: !blocked }">
          <strong>{{ blocked ? 'Blocked' : 'Ready' }}</strong>
          <span>Source type {{ paperForm.source_type }}</span>
          <span>Target {{ paperForm.target }}</span>
          <span>Dataset {{ paperForm.dataset_id || 'optional' }}</span>
        </div>
      </section>

      <section class="timeline-panel">
        <RunTimeline
          title="Paper jobs"
          subtitle="Paper extraction trail"
          :items="paperJobs"
          :events="events"
          :artifacts="artifacts"
          :reports="reports"
          :limit="8"
        />
      </section>
    </div>

    <aside class="side-lane">
      <section class="side-panel">
        <header class="panel-head slim">
          <div>
            <p class="eyebrow">Provenance</p>
            <h3>Source and Artifact Lineage</h3>
          </div>
        </header>
        <ProvenanceViewer :paper-jobs="paperJobs" />
      </section>

      <section class="side-panel">
        <header class="panel-head slim">
          <div>
            <p class="eyebrow">Recent Reports</p>
            <h3>Extraction Output</h3>
          </div>
        </header>
        <div v-if="!reports.length && !artifacts.length" class="empty-state">
          <strong>No extraction output yet</strong>
          <span>Reports and artifacts will appear after paper jobs complete.</span>
        </div>
        <div v-else class="stack-list">
          <article v-for="item in reports.slice(0, 4)" :key="item.report_id || item.id || item.name" class="stack-item">
            <strong>{{ item.name || item.title || item.report_id || item.id }}</strong>
            <small>{{ item.summary || item.description || '-' }}</small>
          </article>
          <article v-for="item in artifacts.slice(0, 4)" :key="item.artifact_id || item.uri" class="stack-item muted">
            <strong>{{ item.artifact_type || 'artifact' }}</strong>
            <small class="mono">{{ item.uri || item.path || '-' }}</small>
          </article>
        </div>
      </section>
    </aside>
  </section>
</template>

<script setup>
import ProvenanceViewer from './ProvenanceViewer.vue';
import RunTimeline from './RunTimeline.vue';

defineProps({
  paperForm: { type: Object, required: true },
  datasets: { type: Array, default: () => [] },
  paperJobs: { type: Array, default: () => [] },
  events: { type: Array, default: () => [] },
  artifacts: { type: Array, default: () => [] },
  reports: { type: Array, default: () => [] },
  loading: { type: Object, required: true },
  blocked: { type: Boolean, default: false },
});
defineEmits(['create-paper-job']);
</script>

<style scoped>
.paper-studio,
.main-lane,
.side-lane,
.stack-list {
  display: grid;
  gap: 1rem;
}

.paper-studio {
  grid-template-columns: minmax(0, 1.35fr) minmax(22rem, 0.8fr);
  align-items: start;
}

.intake-panel,
.timeline-panel,
.side-panel {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: 1rem;
  display: grid;
  gap: 1rem;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.eyebrow,
.stage-label {
  margin: 0 0 0.15rem;
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--clinical-text-muted);
}

h2,
h3 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  font-size: 0.95rem;
  font-weight: 900;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.pipeline-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.75rem;
}

.pipeline-card,
.stack-item,
.empty-state {
  display: grid;
  gap: 0.4rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.pipeline-card strong,
.stack-item strong {
  color: var(--clinical-text);
}

.pipeline-card small,
.stack-item small,
.empty-state span {
  color: var(--clinical-text-muted);
}

.stack-item.muted {
  background: var(--clinical-surface-container);
}

label {
  display: grid;
  gap: 0.35rem;
  color: var(--clinical-text-muted);
}

input,
select,
textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid transparent;
  border-radius: var(--clinical-radius-sm);
  padding: 0.72rem 0.85rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  font: inherit;
}

textarea {
  resize: vertical;
}

.mono {
  font-family: "JetBrains Mono", monospace;
}

.validation-strip {
  display: flex;
  gap: 0.55rem;
  flex-wrap: wrap;
  padding: 0.8rem 0.9rem;
  border-radius: var(--clinical-radius-sm);
  background: rgba(239, 68, 68, 0.06);
  color: var(--clinical-danger);
}

.validation-strip.ok {
  background: rgba(16, 185, 129, 0.08);
  color: var(--clinical-success);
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

@media (max-width: 1320px) {
  .paper-studio {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 960px) {
  .pipeline-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 720px) {
  .pipeline-grid {
    grid-template-columns: 1fr;
  }
}
</style>
