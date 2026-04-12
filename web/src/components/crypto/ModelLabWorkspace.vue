<template>
  <section class="model-bench">
    <div class="summary-strip">
      <article class="summary-card">
        <span class="eyebrow">Active run</span>
        <strong class="mono">{{ currentRun?.name || currentRun?.model_run_id || 'none' }}</strong>
        <small>{{ currentRun?.current_step || currentRun?.status || 'waiting' }}</small>
      </article>
      <article class="summary-card">
        <span class="eyebrow">Best validation</span>
        <strong class="mono">{{ bestVal }}</strong>
        <small>{{ modelRuns.length }} model runs</small>
      </article>
      <article class="summary-card">
        <span class="eyebrow">Artifacts</span>
        <strong class="mono">{{ artifacts.length }}</strong>
        <small>{{ reports.length }} reports</small>
      </article>
      <article class="summary-card">
        <span class="eyebrow">Dataset</span>
        <strong class="mono">{{ modelForm.dataset_id || 'unset' }}</strong>
        <small>{{ modelEndpointHint }}</small>
      </article>
    </div>

    <div class="workspace-grid">
      <aside class="control-column">
        <section class="control-panel">
          <header class="panel-head">
            <div>
              <p class="eyebrow">Model Configuration</p>
              <h2>Diagnostic Bench Control</h2>
            </div>
            <button :disabled="loading.model" @click="$emit('create-model-run')">
              {{ loading.model ? 'Creating...' : 'Create Model Run' }}
            </button>
          </header>

          <div class="form-grid three">
            <label>Dataset<select v-model="modelForm.dataset_id"><option value="">Select dataset</option><option v-for="item in datasets" :key="item.dataset_id" :value="item.dataset_id">{{ item.name || item.dataset_id }}</option></select></label>
            <label>Name<input v-model="modelForm.name" placeholder="Crypto Alpha Model" /></label>
            <label>Version<input v-model="modelForm.version" placeholder="v1" class="mono" /></label>
            <label>Family<select v-model="modelForm.family"><option value="factor_forecast">factor_forecast</option><option value="temporal_model">temporal_model</option><option value="deep_model">deep_model</option><option value="hybrid_model">hybrid_model</option></select></label>
            <label>Target<input v-model="modelForm.target" placeholder="next_return" class="mono" /></label>
            <label>Horizon<input v-model="modelForm.horizon" placeholder="1d" class="mono" /></label>
          </div>

          <div class="form-grid two">
            <label>Feature profile<select v-model="modelForm.feature_profile"><option value="factor_plus_market">factor_plus_market</option><option value="factor_only">factor_only</option><option value="microstructure">microstructure</option><option value="paper_mined">paper_mined</option></select></label>
            <label>Budget<select v-model="modelForm.budget_mode"><option value="low">low</option><option value="balanced">balanced</option><option value="full">full</option></select></label>
          </div>

          <textarea v-model="modelForm.note" rows="5" placeholder="Residual diagnostics, assumptions, calibration intent, or experiment notes." />

          <div class="validation-strip" :class="{ ok: !blocked }">
            <strong>{{ blocked ? 'Blocked' : 'Ready' }}</strong>
            <span>{{ modelEndpointHint }}</span>
            <span>Dataset {{ modelForm.dataset_id || 'unset' }}</span>
          </div>
        </section>

        <section class="control-panel">
          <header class="panel-head slim">
            <div>
              <p class="eyebrow">Run Registry</p>
              <h3>Model Run Trail</h3>
            </div>
            <label class="selector">
              Run
              <select v-model="selectedRunId" @change="loadDiagnostics">
                <option value="">Latest</option>
                <option v-for="item in modelRuns.slice(0, 12)" :key="item.model_run_id" :value="item.model_run_id">
                  {{ item.name || item.model_run_id }}
                </option>
              </select>
            </label>
          </header>
          <RunTimeline title="Model runs" subtitle="Model experiment trail" :items="modelRuns" :limit="8" />
        </section>
      </aside>

      <div class="diagnostic-column">
        <section class="diagnostic-panel">
          <header class="panel-head">
            <div>
              <p class="eyebrow">Residual Diagnostics</p>
              <h2>QQ / ACF / PACF / Stationarity Bench</h2>
            </div>
            <button class="ghost" :disabled="busy.diagnostics || !selectedRunId" @click="loadDiagnostics">
              {{ busy.diagnostics ? 'Loading...' : 'Reload Diagnostics' }}
            </button>
          </header>
          <StatisticalDiagnostics :payload="diagnostics" />
        </section>
      </div>

      <aside class="support-column">
        <section class="support-panel">
          <header class="panel-head slim">
            <div>
              <p class="eyebrow">Model Summary</p>
              <h3>Diagnostics Sidecar</h3>
            </div>
          </header>
          <ModelDiagnostics :runs="modelRuns" :artifacts="artifacts" :reports="reports" :limit="5" />
        </section>

        <section class="support-panel">
          <header class="panel-head slim">
            <div>
              <p class="eyebrow">Artifacts</p>
              <h3>Recent Reports and Artifacts</h3>
            </div>
          </header>
          <div v-if="!artifacts.length && !reports.length" class="empty-state">
            <strong>No sidecar artifacts</strong>
            <span>Reports and diagnostics artifacts will appear after model runs complete.</span>
          </div>
          <div v-else class="stack-list">
            <article v-for="item in artifacts.slice(0, 4)" :key="item.artifact_id || item.uri" class="stack-item">
              <strong>{{ item.artifact_type || 'artifact' }}</strong>
              <small class="mono">{{ item.uri || item.path || '-' }}</small>
            </article>
            <article v-for="item in reports.slice(0, 4)" :key="item.report_id || item.id || item.name" class="stack-item muted">
              <strong>{{ item.name || item.title || item.report_id || item.id }}</strong>
              <small>{{ item.summary || item.description || '-' }}</small>
            </article>
          </div>
        </section>
      </aside>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';

import request from '../../utils/request';
import ModelDiagnostics from './ModelDiagnostics.vue';
import RunTimeline from './RunTimeline.vue';
import StatisticalDiagnostics from './StatisticalDiagnostics.vue';

const props = defineProps({
  modelForm: { type: Object, required: true },
  datasets: { type: Array, default: () => [] },
  modelRuns: { type: Array, default: () => [] },
  artifacts: { type: Array, default: () => [] },
  reports: { type: Array, default: () => [] },
  loading: { type: Object, required: true },
  blocked: { type: Boolean, default: false },
  modelEndpointHint: { type: String, default: '' },
});

defineEmits(['create-model-run']);

const selectedRunId = ref('');
const diagnostics = ref({ status: 'insufficient_data', reason: 'No model run selected.' });
const busy = reactive({ diagnostics: false });

const currentRun = computed(() => props.modelRuns.find((item) => item.model_run_id === selectedRunId.value) || props.modelRuns[0] || null);
const bestVal = computed(() => {
  const values = props.modelRuns
    .map((item) => Number(item.metrics?.validation_metric ?? item.validation_metric))
    .filter((value) => !Number.isNaN(value));
  if (!values.length) return '-';
  return Math.max(...values).toFixed(4);
});

const ensureSelectedRun = () => {
  if (!selectedRunId.value && props.modelRuns.length) {
    selectedRunId.value = props.modelRuns[0].model_run_id;
  }
};

const loadDiagnostics = async () => {
  ensureSelectedRun();
  if (!selectedRunId.value) {
    diagnostics.value = { status: 'insufficient_data', reason: 'No model run selected.' };
    return;
  }
  busy.diagnostics = true;
  try {
    diagnostics.value = await request({ url: `/api/crypto/analysis/statistical/model_run/${selectedRunId.value}`, method: 'get' });
  } finally {
    busy.diagnostics = false;
  }
};

watch(
  () => props.modelRuns,
  () => {
    ensureSelectedRun();
    if (selectedRunId.value) loadDiagnostics();
  },
  { deep: true },
);

onMounted(() => {
  ensureSelectedRun();
  loadDiagnostics();
});
</script>

<style scoped>
.model-bench,
.control-column,
.diagnostic-column,
.support-column,
.stack-list {
  display: grid;
  gap: 1rem;
}

.summary-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.75rem;
}

.summary-card,
.control-panel,
.diagnostic-panel,
.support-panel {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: 1rem;
  display: grid;
  gap: 0.9rem;
}

.summary-card {
  background: var(--clinical-surface-lowest);
  border: 1px solid var(--clinical-ghost-border);
}

.summary-card strong,
.mono {
  font-family: "JetBrains Mono", monospace;
}

.summary-card strong {
  color: var(--clinical-primary);
}

.summary-card small,
.stack-item small,
.stack-item span,
.empty-state span {
  color: var(--clinical-text-muted);
}

.workspace-grid {
  display: grid;
  grid-template-columns: minmax(0, 0.82fr) minmax(0, 1.18fr) minmax(20rem, 0.72fr);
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

.form-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.75rem;
}

.form-grid.two {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

label {
  display: grid;
  gap: 0.35rem;
  color: var(--clinical-text-muted);
}

.selector {
  min-width: 14rem;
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

.stack-item,
.empty-state {
  display: grid;
  gap: 0.35rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.stack-item.muted {
  background: var(--clinical-surface-container);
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

button.ghost {
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  border: 1px solid var(--clinical-ghost-border);
}

button:disabled {
  opacity: 0.45;
}

@media (max-width: 1320px) {
  .workspace-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 900px) {
  .summary-strip,
  .form-grid,
  .form-grid.two {
    grid-template-columns: 1fr;
  }
}
</style>
