<template>
  <section class="factor-lab">
    <div class="main-lane">
      <section class="control-strip">
        <header class="strip-head">
          <div>
            <p class="eyebrow">Factor Lab</p>
            <h2>Natural Language Intent, Symbolic Formulation, and Orthogonal Research</h2>
          </div>
          <div class="strip-actions">
            <span class="chip">loops {{ researchForm.loop_n }}</span>
            <span class="chip">llm {{ estimatedLlmCalls }}</span>
            <button :disabled="blocked || loading.research" @click="$emit('create-research-run')">
              {{ loading.research ? 'Creating...' : 'Create Research Run' }}
            </button>
          </div>
        </header>

        <div class="control-grid">
          <label>Dataset<select v-model="researchForm.dataset_id"><option value="">Select dataset</option><option v-for="item in datasets" :key="item.dataset_id" :value="item.dataset_id">{{ item.name || item.dataset_id }}</option></select></label>
          <label>Loop count<input v-model.number="researchForm.loop_n" type="number" min="1" max="50" class="mono" /></label>
          <label>Embargo days<input v-model.number="researchForm.embargo_days" type="number" min="0" max="30" class="mono" /></label>
          <label>Run mode<select v-model="researchForm.run_mode"><option value="offline_validation">offline validation</option><option value="paper_smoke">paper smoke</option><option value="real_llm_run">real LLM run</option></select></label>
          <label>Budget<select v-model="researchForm.budget_mode"><option value="low">low</option><option value="balanced">balanced</option><option value="full">full</option></select></label>
          <label>Max LLM calls<input v-model.number="researchForm.max_llm_calls" type="number" min="1" max="1000" class="mono" /></label>
        </div>

        <div class="validation-strip" :class="{ ok: !blocked }">
          <strong>{{ blocked ? 'Blocked' : 'Ready' }}</strong>
          <span v-for="message in splitMessages" :key="message">{{ message }}</span>
        </div>
      </section>

      <section class="editor-board">
        <FactorSymbolicInput :busy="busy.proposal" @submit="createProposal" />
        <FactorProposalBoard :proposals="proposals" />
      </section>

      <section class="lab-grid">
        <OrthogonalizationLab :payload="orthPayload" :busy="busy.orth" @run="runOrthogonalization" />
        <div class="side-stack">
          <div class="metrics-panel">
            <header class="panel-head">
              <div>
                <p class="eyebrow">Backtest Metrics</p>
                <h3>Recent Backtest Signals</h3>
              </div>
            </header>
            <div v-if="!backtests.length" class="empty-state">
              <strong>No backtests yet</strong>
              <span>Orthogonalization will fall back to proposal metadata until backtests are available.</span>
            </div>
            <div v-else class="metrics-list">
              <article v-for="item in backtests.slice(0, 6)" :key="item.backtest_id" class="metric-card">
                <strong class="truncate-id" :title="item.strategy_id || item.backtest_id">{{ item.strategy_id || item.backtest_id }}</strong>
                <small>Sharpe {{ formatMetric(item.metrics?.sharpe) }} | RankIC {{ formatMetric(item.metrics?.rank_ic) }}</small>
                <span>Turnover {{ formatMetric(item.metrics?.turnover) }} | AnnRet {{ formatMetric(item.metrics?.annualized_return_net) }}</span>
              </article>
            </div>
          </div>

          <RunTimeline
            title="Research runs"
            subtitle="Factor research timeline"
            :items="researchRuns"
            :limit="8"
          />
        </div>
      </section>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue';

import request from '../../utils/request';
import FactorProposalBoard from './FactorProposalBoard.vue';
import FactorSymbolicInput from './FactorSymbolicInput.vue';
import OrthogonalizationLab from './OrthogonalizationLab.vue';
import RunTimeline from './RunTimeline.vue';

const props = defineProps({
  researchForm: { type: Object, required: true },
  datasets: { type: Array, default: () => [] },
  researchRuns: { type: Array, default: () => [] },
  backtests: { type: Array, default: () => [] },
  splitMessages: { type: Array, default: () => [] },
  estimatedLlmCalls: { type: Number, default: 0 },
  blocked: { type: Boolean, default: false },
  loading: { type: Object, required: true },
  formatMetric: { type: Function, required: true },
});

defineEmits(['create-research-run']);

const proposals = ref([]);
const orthPayload = ref({ status: 'insufficient_data', reason: 'Need at least two factor vectors.' });
const busy = reactive({
  proposal: false,
  orth: false,
});

const loadProposals = async () => {
  const response = await request({ url: '/api/crypto/factor-proposals', method: 'get' });
  proposals.value = Array.isArray(response) ? response : response?.factor_proposals || [];
};

const createProposal = async (payload) => {
  busy.proposal = true;
  try {
    const saved = await request({
      url: '/api/crypto/factor-proposals',
      method: 'post',
      headers: { 'Content-Type': 'application/json' },
      data: payload,
    });
    proposals.value = [saved, ...proposals.value.filter((item) => item.proposal_id !== saved.proposal_id)];
  } finally {
    busy.proposal = false;
  }
};

const orthSourcePayload = () => {
  const vectorRows = props.backtests
    .map((item) => ({
      label: item.strategy_id || item.backtest_id,
      vector: [
        Number(item.metrics?.rank_ic),
        Number(item.metrics?.sharpe),
        Number(item.metrics?.turnover),
        Number(item.metrics?.annualized_return_net),
      ],
    }))
    .filter((item) => item.vector.every((value) => !Number.isNaN(value)));
  if (vectorRows.length >= 2) {
    return {
      labels: vectorRows.map((item) => item.label),
      vectors: vectorRows.map((item) => item.vector),
    };
  }
  const proposalRows = proposals.value
    .map((item) => ({
      label: item.title || item.proposal_id,
      vector: [
        Number(item.quality_score ?? 0),
        Number((item.expression_tree?.operators || []).length),
        Number((item.expression_tree?.tokens || []).length),
      ],
    }))
    .filter((item) => item.vector.every((value) => !Number.isNaN(value)));
  if (proposalRows.length >= 2) {
    return {
      labels: proposalRows.map((item) => item.label),
      vectors: proposalRows.map((item) => item.vector),
    };
  }
  return null;
};

const runOrthogonalization = async () => {
  const payload = orthSourcePayload();
  if (!payload) {
    orthPayload.value = { status: 'insufficient_data', reason: 'Need at least two backtest vectors or proposal vectors.' };
    return;
  }
  busy.orth = true;
  try {
    orthPayload.value = await request({
      url: '/api/crypto/factor-orthogonalization',
      method: 'post',
      headers: { 'Content-Type': 'application/json' },
      data: payload,
    });
  } finally {
    busy.orth = false;
  }
};

onMounted(async () => {
  await loadProposals();
  await runOrthogonalization();
});
</script>

<style scoped>
.factor-lab,.main-lane,.side-stack,.metrics-list { display: grid; gap: 0.55rem; }

.control-strip,
.metrics-panel {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: 0.68rem;
  display: grid;
  gap: 0.55rem;
}

.strip-head,
.strip-actions,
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
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 900;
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

.control-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 0.45rem; }

.control-grid label {
  display: grid;
  gap: 0.35rem;
  color: var(--clinical-text-muted);
}

.control-grid input,
.control-grid select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid transparent;
  border-radius: var(--clinical-radius-sm);
  padding: 0.72rem 0.85rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  font: inherit;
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

.editor-board {
  display: grid;
  grid-template-columns: minmax(0, 1.18fr) minmax(0, 0.92fr);
  gap: 0.55rem;
}

.lab-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(20rem, 0.72fr);
  gap: 0.55rem;
}

.metric-card,
.empty-state {
  display: grid;
  gap: 0.24rem;
  padding: 0.58rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.metric-card small,
.metric-card span,
.empty-state span {
  color: var(--clinical-text-muted);
  font-size: 0.78rem;
  line-height: 1.25;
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

button:disabled {
  opacity: 0.45;
}

@media (max-width: 1320px) {
  .editor-board,
  .lab-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 960px) {
  .control-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 720px) {
  .control-grid {
    grid-template-columns: 1fr;
  }
}
</style>
