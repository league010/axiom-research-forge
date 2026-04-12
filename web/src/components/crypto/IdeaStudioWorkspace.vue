<template>
  <section class="idea-studio">
    <div class="main-lane">
      <section class="idea-panel">
        <header class="panel-head">
          <div>
            <p class="eyebrow">Idea Studio</p>
            <h2>Natural Language Hypothesis Pipeline and Linked Run Convergence</h2>
          </div>
          <div class="action-strip">
            <button :disabled="loading.idea" @click="$emit('create-idea-job', payload)">Create Idea Job</button>
            <button class="ghost" :disabled="!selectedJobId || loading.idea" @click="$emit('run-idea-job', selectedJobId)">Run Loop</button>
            <button class="ghost" :disabled="!selectedJobId || linkedBusy" @click="refreshLinkedRuns">
              {{ linkedBusy ? 'Refreshing...' : 'Refresh Linked Runs' }}
            </button>
          </div>
        </header>

        <textarea
          v-model="draft.idea_text"
          rows="6"
          placeholder="Describe a factor, strategy, or model hypothesis in plain language. The loop will convert it into candidates and linked research objects."
        />

        <div class="form-grid four">
          <label>Target<select v-model="draft.target_type"><option value="factor">factor</option><option value="strategy">strategy</option><option value="model">model</option></select></label>
          <label>Dataset<select v-model="draft.dataset_id"><option value="">Optional</option><option v-for="item in datasets" :key="item.dataset_id" :value="item.dataset_id">{{ item.name || item.dataset_id }}</option></select></label>
          <label>Objective<select v-model="draft.objective"><option value="rank_ic">rank_ic</option><option value="sharpe">sharpe</option><option value="annualized_return_net">annualized_return_net</option><option value="validation_metric">validation_metric</option></select></label>
          <label>Loops<input v-model.number="draft.loop_n" type="number" min="1" max="10" class="mono" /></label>
          <label>Execution<select v-model="draft.execution_mode"><option value="offline">offline candidate search</option><option value="real_rdloop">real RDLoop task</option></select></label>
          <label>Step N<input v-model.number="draft.step_n" type="number" min="1" placeholder="optional" class="mono" /></label>
          <label>Duration<input v-model="draft.all_duration" placeholder="optional, e.g. 30m" class="mono" /></label>
          <label>Base features<input v-model="draft.base_features_path" placeholder="optional path" class="mono" /></label>
        </div>

        <div v-if="draft.execution_mode === 'real_rdloop'" class="warning-strip">
          <strong>real RDLoop mode</strong>
          <span>Creates async ResearchRun/ModelRun tasks. Candidate metrics update only after linked runs emit artifacts and reports.</span>
        </div>
      </section>

      <section class="ledger-grid">
        <article class="ledger-panel">
          <header class="panel-head slim">
            <div>
              <p class="eyebrow">Idea Jobs</p>
              <h3>Hypothesis Queue</h3>
            </div>
          </header>
          <div class="ledger-list">
            <article
              v-for="job in jobs.slice(0, 8)"
              :key="job.idea_job_id"
              class="ledger-item selectable"
              :class="{ active: selectedJobId === job.idea_job_id }"
              @click="selectJob(job.idea_job_id)"
            >
              <div class="top-line">
                <strong>{{ job.target_type }}</strong>
                <span :class="['status', tone(job.status)]">{{ job.status }}</span>
              </div>
              <p>{{ job.idea_text }}</p>
              <small>objective {{ job.objective }} | best {{ job.best_candidate_id || '-' }}</small>
            </article>
          </div>
        </article>

        <article class="ledger-panel">
          <header class="panel-head slim">
            <div>
              <p class="eyebrow">Candidates</p>
              <h3>Generated Candidate Set</h3>
            </div>
          </header>
          <div class="ledger-list">
            <article v-for="candidate in candidates.slice(0, 8)" :key="candidate.candidate_id" class="ledger-item">
              <div class="top-line">
                <strong>{{ candidate.name }}</strong>
                <span class="mono">{{ fmt(candidate.score) }}</span>
              </div>
              <p>{{ candidate.hypothesis }}</p>
              <small>{{ candidate.linked_object_type || '-' }} {{ candidate.linked_object_id || '' }} | {{ candidate.metrics?.linked_task_status || candidate.status }}</small>
              <div class="candidate-actions">
                <button class="ghost" @click="$emit('promote-candidate', { ideaJobId: candidate.idea_job_id, candidateId: candidate.candidate_id })">Promote</button>
                <button class="ghost" :disabled="!candidate.linked_object_id" @click="openCandidate(candidate)">Open Linked Run</button>
              </div>
            </article>
          </div>
        </article>
      </section>
    </div>

    <aside class="side-lane">
      <section class="side-panel">
        <header class="panel-head slim">
          <div>
            <p class="eyebrow">Linked Run Details</p>
            <h3>Candidate Convergence</h3>
          </div>
        </header>
        <div v-if="!linkedRuns.length" class="empty-state">
          <strong>No linked runs yet</strong>
          <span>Select an idea job and refresh after linked tasks advance.</span>
        </div>
        <div v-else class="ledger-list">
          <article v-for="item in linkedRuns.slice(0, 6)" :key="`${item.candidate_id}-${item.linked_object_id}`" class="ledger-item">
            <div class="top-line">
              <strong>{{ item.candidate_name || item.linked_object_id }}</strong>
              <span :class="['status', tone(item.status)]">{{ item.status || '-' }}</span>
            </div>
            <p>{{ item.summary }}</p>
            <small>{{ item.linked_object_type }} {{ item.linked_object_id }}</small>
            <div class="metric-strip">
              <span v-if="item.metrics?.rank_ic !== undefined">RankIC {{ fmt(item.metrics.rank_ic) }}</span>
              <span v-if="item.metrics?.validation_metric !== undefined">Val {{ fmt(item.metrics.validation_metric) }}</span>
              <span v-if="item.metrics?.test_metric !== undefined">Test {{ fmt(item.metrics.test_metric) }}</span>
              <span>Artifacts {{ item.artifacts?.length || 0 }}</span>
              <span>Reports {{ item.reports?.length || 0 }}</span>
            </div>
            <div class="candidate-actions">
              <button class="ghost" @click="openLinkedEntry(item)">Go To Workspace</button>
              <button class="ghost" @click="$emit('navigate-linked-run', { tab: 'analysis', ownerType: item.analysis_owner_type || item.linked_object_type, ownerId: item.analysis_owner_id || item.linked_object_id })">Open Analysis</button>
            </div>
          </article>
        </div>
      </section>
    </aside>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';

import request from '../../utils/request';

const props = defineProps({
  datasets: { type: Array, default: () => [] },
  jobs: { type: Array, default: () => [] },
  candidates: { type: Array, default: () => [] },
  loading: { type: Object, required: true },
  tone: { type: Function, required: true },
});

const emit = defineEmits(['create-idea-job', 'run-idea-job', 'promote-candidate', 'select-job', 'navigate-linked-run']);

const selectedJobId = ref('');
const linkedRuns = ref([]);
const linkedBusy = ref(false);
const draft = reactive({
  idea_text: '',
  target_type: 'factor',
  dataset_id: '',
  objective: 'rank_ic',
  loop_n: 3,
  execution_mode: 'offline',
  step_n: '',
  all_duration: '',
  base_features_path: '',
});

const payload = computed(() => ({ ...draft }));
const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(4));

const loadLinkedRuns = async (jobId) => {
  if (!jobId) {
    linkedRuns.value = [];
    return;
  }
  linkedBusy.value = true;
  try {
    const response = await request({ url: `/api/crypto/idea-jobs/${jobId}/linked-runs`, method: 'get' });
    linkedRuns.value = Array.isArray(response) ? response : response?.linked_runs || [];
  } finally {
    linkedBusy.value = false;
  }
};

const refreshLinkedRuns = async () => {
  if (!selectedJobId.value) return;
  linkedBusy.value = true;
  try {
    const response = await request({
      url: `/api/crypto/idea-jobs/${selectedJobId.value}/refresh`,
      method: 'post',
      headers: { 'Content-Type': 'application/json' },
      data: {},
    });
    linkedRuns.value = response?.linked_runs || [];
    emit('select-job', selectedJobId.value);
  } finally {
    linkedBusy.value = false;
  }
};

const workspaceFor = (linkedType) => {
  if (linkedType === 'research_run') return 'factor';
  if (linkedType === 'model_run') return 'model';
  if (linkedType === 'paper_job') return 'paper';
  return 'analysis';
};

const openCandidate = (candidate) => {
  emit('navigate-linked-run', {
    tab: workspaceFor(candidate.linked_object_type),
    ownerType: candidate.linked_object_type,
    ownerId: candidate.linked_object_id,
  });
};

const openLinkedEntry = (entry) => {
  emit('navigate-linked-run', {
    tab: entry.target_workspace || workspaceFor(entry.linked_object_type),
    ownerType: entry.linked_object_type,
    ownerId: entry.linked_object_id,
  });
};

const selectJob = async (jobId) => {
  selectedJobId.value = jobId;
  emit('select-job', jobId);
  await loadLinkedRuns(jobId);
};

watch(
  () => props.jobs,
  async (jobs) => {
    if (!selectedJobId.value && jobs.length) {
      selectedJobId.value = jobs[0].idea_job_id;
      emit('select-job', selectedJobId.value);
      await loadLinkedRuns(selectedJobId.value);
    }
  },
  { deep: true },
);

onMounted(async () => {
  if (props.jobs.length) {
    selectedJobId.value = props.jobs[0].idea_job_id;
    emit('select-job', selectedJobId.value);
    await loadLinkedRuns(selectedJobId.value);
  }
});
</script>

<style scoped>
.idea-studio,
.main-lane,
.side-lane,
.ledger-list {
  display: grid;
  gap: 1rem;
}

.idea-studio {
  grid-template-columns: minmax(0, 1.35fr) minmax(22rem, 0.8fr);
  align-items: start;
}

.idea-panel,
.ledger-panel,
.side-panel {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: 1rem;
  display: grid;
  gap: 1rem;
}

.panel-head,
.action-strip,
.top-line,
.candidate-actions,
.metric-strip {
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
  gap: 0.75rem;
}

.four {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

textarea,
input,
select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid transparent;
  border-radius: var(--clinical-radius-sm);
  padding: 0.72rem 0.85rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  font: inherit;
}

label {
  display: grid;
  gap: 0.35rem;
  color: var(--clinical-text-muted);
}

.warning-strip {
  display: grid;
  gap: 0.25rem;
  padding: 0.8rem 0.9rem;
  border-radius: var(--clinical-radius-sm);
  background: rgba(239, 68, 68, 0.06);
  color: var(--clinical-danger);
}

.ledger-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

.ledger-item,
.empty-state {
  display: grid;
  gap: 0.35rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.ledger-item.selectable {
  cursor: pointer;
}

.ledger-item.active {
  background: var(--clinical-surface-highest);
}

.ledger-item p,
.ledger-item small,
.metric-strip span,
.empty-state span {
  color: var(--clinical-text-muted);
}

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

.mono {
  font-family: "JetBrains Mono", monospace;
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
  .idea-studio {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 960px) {
  .four,
  .ledger-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 720px) {
  .four,
  .ledger-grid {
    grid-template-columns: 1fr;
  }
}
</style>
