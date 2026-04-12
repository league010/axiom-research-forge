<template>
  <section class="analysis-workbench terminal-cockpit">
    <section class="control-panel terminal-rail">
      <header class="panel-header">
        <div>
          <p class="eyebrow">Analysis Workbench</p>
          <h2>Context Selection / Mathematical Panels / Drilldown</h2>
        </div>
        <div class="chip-row compact-stack">
          <span class="chip">contexts {{ contextOptions.length }}</span>
          <span class="chip">{{ selectedContext?.type || 'none' }}</span>
          <span class="chip truncate-id" :title="selectedContext?.label">{{ selectedContext?.label || 'no selection' }}</span>
        </div>
      </header>

      <div class="selector-grid">
        <label>
          Dataset Filter
          <select v-model="selectedDatasetId">
            <option value="">All datasets</option>
            <option v-for="dataset in datasets" :key="dataset.dataset_id" :value="dataset.dataset_id">
              {{ dataset.name || dataset.dataset_id }}
            </option>
          </select>
        </label>

        <label>
          Context Type
          <select v-model="selectedContextType">
            <option v-for="type in contextTypes" :key="type.value" :value="type.value">
              {{ type.label }}
            </option>
          </select>
        </label>

        <label>
          Context Object
          <select v-model="selectedContextId">
            <option v-for="item in filteredContextOptions" :key="`${item.type}:${item.id}`" :value="item.id">
              {{ item.label }}
            </option>
          </select>
        </label>
      </div>

      <div class="tab-row">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          :class="{ active: activeTab === tab.key }"
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
        </button>
      </div>
    </section>

    <section class="analysis-grid terminal-main">
      <div class="math-column">
        <section class="cockpit-panel">
          <header class="panel-header slim">
            <div>
              <p class="eyebrow">Math Panel</p>
              <h3>{{ activeTabMeta.label }}</h3>
            </div>
            <span class="chip">{{ activePayload?.summary_cards?.length || 0 }} cards</span>
          </header>

          <div v-if="loading" class="empty-state">
            <strong>Loading analysis payload</strong>
            <span>Context-linked diagnostics are being refreshed.</span>
          </div>
          <div v-else-if="error" class="empty-state danger">
            <strong>Analysis load failed</strong>
            <span>{{ error }}</span>
          </div>
          <div v-else class="panel-stack">
            <FactorDiagnostics
              v-if="activeTab === 'factor'"
              :backtests="factorBacktests"
              :limit="6"
              :payload="analysis.factor"
              empty-label="Factor diagnostics need linked research/backtest context."
            />
            <ModelDiagnostics
              v-else-if="activeTab === 'model'"
              :runs="selectedModelRuns"
              :artifacts="modelArtifacts"
              :reports="modelReports"
              :limit="6"
              :payload="analysis.model"
              empty-label="Model diagnostics need a model run context."
            />
            <StrategyAnalytics
              v-else-if="activeTab === 'strategy'"
              :strategies="selectedStrategies"
              :approvals="approvals"
              :orders="orders"
              :positions="positions"
              :limit="4"
              :payload="analysis.strategy"
            />
            <TradeQuality
              v-else-if="activeTab === 'execution'"
              :orders="orders"
              :positions="positions"
              :artifacts="analysisArtifacts"
              :payload="analysis.execution"
            />
            <StatisticalDiagnostics
              v-else
              :payload="analysis.statistical"
            />
          </div>
        </section>

        <section class="cockpit-panel">
          <header class="panel-header slim">
            <div>
              <p class="eyebrow">Drilldown</p>
              <h3>Tables / Details / Why It Matters</h3>
            </div>
          </header>

          <div class="table-key-row">
            <button
              v-for="table in activeTables"
              :key="table.key"
              :class="{ active: selectedTableKey === table.key }"
              @click="selectedTableKey = table.key"
            >
              {{ table.title }}
            </button>
          </div>

          <div v-if="!selectedTable" class="empty-state">
            <strong>No table selected</strong>
            <span>Choose a detail table from the current analysis payload.</span>
          </div>
          <div v-else class="table-panel">
            <div class="table-head">
              <strong>{{ selectedTable.title }}</strong>
              <span class="chip">{{ selectedTable.rows?.length || 0 }} rows</span>
            </div>
            <p v-if="selectedTable.why" class="table-why">{{ selectedTable.why }}</p>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th v-for="column in selectedTable.columns" :key="column">{{ column }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(row, index) in selectedTable.rows.slice(0, 16)" :key="`${selectedTable.key}-${index}`">
                    <td v-for="column in selectedTable.columns" :key="column">{{ formatValue(row[column]) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </div>

      <aside class="intel-column terminal-inspector">
        <section class="cockpit-panel">
          <header class="panel-header slim">
            <div>
              <p class="eyebrow">Decision Layer</p>
              <h3>Comparison / Notebook / Reports</h3>
            </div>
          </header>
          <div class="panel-stack">
            <div v-if="linkedActions.length" class="linked-actions">
              <button
                v-for="action in linkedActions"
                :key="action.key"
                class="ghost"
                @click="activateLinkedAction(action)"
              >
                {{ action.label }}
              </button>
            </div>

            <AnalysisAssistant :context="selectedContext" :payload="activePayload" :active-tab="activeTab" />

            <ComparisonStudio
              :comparisons="comparisons"
              :candidates="comparisonCandidates"
              :current-context="selectedContext"
              :current-payload="activePayload"
              @create-comparison="$emit('create-comparison', $event)"
            />

            <details class="terminal-details">
              <summary>Decision Notebook</summary>
              <DecisionNotebook
                :memos="memos"
                :context="selectedContext"
                :assistant-summary="assistantSummary"
                @create-memo="$emit('create-memo', $event)"
                @create-review="$emit('create-review', $event)"
                @shortlist="$emit('shortlist', $event)"
                @create-session="$emit('create-session', $event)"
              />
            </details>

            <details class="terminal-details">
              <summary>Report Builder</summary>
              <ReportBuilder
                :reports="analysisReports"
                :artifacts="analysisArtifacts"
                :backtests="backtests"
                :research-runs="researchRuns"
                :model-runs="modelRuns"
                :paper-jobs="paperJobs"
                :context="selectedContext"
                :payloads="analysis"
                :limit="6"
              />
            </details>
          </div>
        </section>
      </aside>
    </section>
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';

import { extractCryptoErrorMessage, loadOptionalCryptoObject } from '../../utils/cryptoApi';
import AnalysisAssistant from './AnalysisAssistant.vue';
import ComparisonStudio from './ComparisonStudio.vue';
import DecisionNotebook from './DecisionNotebook.vue';
import FactorDiagnostics from './FactorDiagnostics.vue';
import ModelDiagnostics from './ModelDiagnostics.vue';
import ReportBuilder from './ReportBuilder.vue';
import StatisticalDiagnostics from './StatisticalDiagnostics.vue';
import StrategyAnalytics from './StrategyAnalytics.vue';
import TradeQuality from './TradeQuality.vue';

const props = defineProps({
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
  factorVerifications: { type: Array, default: () => [] },
  statisticalPayload: { type: Object, default: () => ({ status: 'insufficient_data' }) },
});

defineEmits(['create-comparison', 'create-memo', 'create-review', 'shortlist', 'create-session']);

const tabs = [
  { key: 'factor', label: 'Factor' },
  { key: 'model', label: 'Model' },
  { key: 'strategy', label: 'Strategy' },
  { key: 'execution', label: 'Execution' },
  { key: 'statistical', label: 'Statistical' },
];
const contextTypes = [
  { value: 'backtest', label: 'Backtest' },
  { value: 'research_run', label: 'Research Run' },
  { value: 'model_run', label: 'Model Run' },
  { value: 'strategy', label: 'Strategy' },
  { value: 'execution_plan', label: 'Execution Plan' },
  { value: 'factor_verification', label: 'Factor Verification' },
];

const defaultContextTypeOrder = ['factor_verification', 'backtest', 'model_run', 'execution_plan', 'research_run', 'strategy'];

const loading = ref(false);
const error = ref('');
const selectedDatasetId = ref('');
const selectedContextType = ref('backtest');
const selectedContextId = ref('');
const activeTab = ref('factor');
const selectedTableKey = ref('');
const analysis = reactive({
  factor: { status: 'insufficient_data', warnings: [], tables: {} },
  model: { status: 'insufficient_data', warnings: [], tables: {} },
  strategy: { status: 'insufficient_data', warnings: [], tables: {} },
  execution: { status: 'insufficient_data', warnings: [], tables: {} },
  statistical: { status: 'insufficient_data', warnings: [], tables: {} },
});

const contextOptions = computed(() => {
  const rows = [];
  for (const item of props.backtests) {
    rows.push({
      id: item.backtest_id,
      type: 'backtest',
      dataset_id: item.dataset_id,
      label: `${item.strategy_id || 'backtest'} · ${item.backtest_id}`,
      linkedStrategyId: item.strategy_id,
    });
  }
  for (const item of props.researchRuns) {
    rows.push({
      id: item.research_run_id,
      type: 'research_run',
      dataset_id: item.dataset_id,
      label: `${item.name || 'research'} · ${item.research_run_id}`,
    });
  }
  for (const item of props.modelRuns) {
    rows.push({
      id: item.model_run_id,
      type: 'model_run',
      dataset_id: item.dataset_id,
      label: `${item.name || 'model'} · ${item.model_run_id}`,
    });
  }
  for (const item of props.strategies) {
    rows.push({
      id: item.strategy_id,
      type: 'strategy',
      dataset_id: '',
      label: `${item.name || 'strategy'} · ${item.strategy_id}`,
    });
  }
  for (const item of props.approvals) {
    rows.push({
      id: item.plan_id,
      type: 'execution_plan',
      dataset_id: '',
      label: `${item.strategy_id || 'plan'} · ${item.plan_id}`,
    });
  }
  for (const item of props.factorVerifications) {
    rows.push({
      id: item.verification_id,
      type: 'factor_verification',
      dataset_id: item.dataset_id,
      label: `${item.primary_factor || 'factor_verification'} · ${item.verification_id}`,
    });
  }
  return rows;
});

const filteredContextOptions = computed(() =>
  contextOptions.value
    .filter((item) => item.type === selectedContextType.value)
    .filter((item) => !selectedDatasetId.value || !item.dataset_id || item.dataset_id === selectedDatasetId.value),
);

const selectedContext = computed(() => filteredContextOptions.value.find((item) => item.id === selectedContextId.value) || null);
const activeTabMeta = computed(() => tabs.find((tab) => tab.key === activeTab.value) || tabs[0]);
const activePayload = computed(() => analysis[activeTab.value] || { status: 'insufficient_data', tables: {} });
const activeTables = computed(() => {
  const tables = activePayload.value?.tables || {};
  return Object.entries(tables).map(([key, table]) => ({ key, ...(table || {}) }));
});
const selectedTable = computed(() => activeTables.value.find((table) => table.key === selectedTableKey.value) || activeTables.value[0] || null);

const factorBacktests = computed(() => {
  if (!selectedContext.value) return props.backtests;
  if (selectedContext.value.type === 'backtest') {
    return props.backtests.filter((item) => item.backtest_id === selectedContext.value.id);
  }
  if (selectedContext.value.dataset_id) {
    return props.backtests.filter((item) => !item.dataset_id || item.dataset_id === selectedContext.value.dataset_id);
  }
  return props.backtests;
});

const selectedModelRuns = computed(() => {
  if (!selectedContext.value) return props.modelRuns;
  return props.modelRuns.filter((item) => item.model_run_id === selectedContext.value.id);
});

const selectedStrategies = computed(() => {
  if (!selectedContext.value) return props.strategies;
  if (selectedContext.value.type === 'strategy') {
    return props.strategies.filter((item) => item.strategy_id === selectedContext.value.id);
  }
  if (selectedContext.value.type === 'backtest') {
    return props.strategies.filter((item) => item.strategy_id === selectedContext.value.linkedStrategyId);
  }
  return props.strategies;
});

const comparisonCandidates = computed(() =>
  contextOptions.value.map((item) => ({
    id: item.id,
    type: item.type,
    label: item.label,
    dataset_id: item.dataset_id,
    linkedStrategyId: item.linkedStrategyId,
  })),
);

const assistantSummary = computed(() => {
  const summary = activePayload.value?.assistant_summary || {};
  if (summary.conclusion || summary.risk || summary.suspicion || summary.next_step) {
    return summary;
  }
  return {
    conclusion: (activePayload.value?.insights || [])[0] || '',
    conclusion_detail: '',
    risk: (activePayload.value?.warnings || [])[0] || '',
    risk_detail: '',
    suspicion: '',
    suspicion_detail: '',
    next_step: (activePayload.value?.next_actions || [])[0] || '',
    next_step_detail: '',
    confidence: 'weak',
  };
});

const linkedActions = computed(() => {
  const linked = activePayload.value?.linked_contexts || {};
  const actions = [];
  if (linked.dataset_id) {
    const dataset = props.datasets.find((item) => item.dataset_id === linked.dataset_id);
    actions.push({
      key: `dataset:${linked.dataset_id}`,
      action: 'dataset',
      datasetId: linked.dataset_id,
      label: `Jump to dataset · ${dataset?.name || linked.dataset_id}`,
    });
  }

  const contextCandidates = [
    ['research_run', linked.research_run_id, 'Jump to research run'],
    ['model_run', linked.model_run_id, 'Jump to model run'],
    ['strategy', linked.strategy_id, 'Jump to strategy'],
  ];
  for (const [type, id, prefix] of contextCandidates) {
    if (!id) continue;
    const option = contextOptions.value.find((item) => item.type === type && item.id === id);
    actions.push({
      key: `${type}:${id}`,
      action: 'context',
      type,
      id,
      datasetId: option?.dataset_id || linked.dataset_id || '',
      label: `${prefix} · ${option?.label || id}`,
    });
  }

  for (const planId of linked.execution_plan_ids || []) {
    const option = contextOptions.value.find((item) => item.type === 'execution_plan' && item.id === planId);
    if (!option) continue;
    actions.push({
      key: `execution_plan:${planId}`,
      action: 'context',
      type: 'execution_plan',
      id: planId,
      datasetId: option.dataset_id || linked.dataset_id || '',
      label: `Jump to execution plan · ${option.label}`,
    });
  }
  return actions.slice(0, 5);
});

const resetPayloads = () => {
  for (const key of ['factor', 'model', 'strategy', 'execution', 'statistical']) {
    analysis[key] = { status: 'insufficient_data', warnings: [], tables: {} };
  }
};

const applyPayload = async (key, loader) => {
  try {
    analysis[key] = await loader();
  } catch (err) {
    analysis[key] = { status: 'insufficient_data', warnings: [extractCryptoErrorMessage(err)], tables: {} };
  }
};

const localBacktestFactorPayload = (backtest) => {
  if (!backtest) return { status: 'insufficient_data', warnings: ['No backtest context selected.'], tables: {} };
  const metrics = backtest.metrics || {};
  const rows = factorBacktests.value.map((item) => ({
    backtest_id: item.backtest_id,
    strategy_id: item.strategy_id,
    rank_ic: item.metrics?.rank_ic,
    sharpe: item.metrics?.sharpe,
    annualized_return_net: item.metrics?.annualized_return_net,
    turnover: item.metrics?.turnover,
  }));
  return {
    status: 'ok',
    summary_cards: [
      { key: 'rank_ic', label: 'RankIC', value: metrics.rank_ic, tone: (metrics.rank_ic || 0) > 0 ? 'success' : 'warn' },
      { key: 'sharpe', label: 'Sharpe', value: metrics.sharpe, tone: (metrics.sharpe || 0) > 1 ? 'success' : 'warn' },
      { key: 'ann_ret', label: 'Ann Return', value: metrics.annualized_return_net, tone: 'neutral' },
      { key: 'turnover', label: 'Turnover', value: metrics.turnover, tone: 'warn' },
    ],
    charts: [{ key: 'leaderboard', title: 'Backtest Leaderboard', kind: 'scatter', rows }],
    tables: {
      leaderboard: {
        title: 'Backtest Leaderboard',
        columns: ['backtest_id', 'strategy_id', 'rank_ic', 'sharpe', 'annualized_return_net', 'turnover'],
        rows,
        why: 'Compare peer backtests before trusting one promising candidate.',
      },
    },
    insights: (metrics.rank_ic || 0) > 0.03 ? ['Selected backtest shows usable cross-sectional signal quality.'] : [],
    warnings: (metrics.turnover || 0) > 0.35 ? ['Turnover is high and may erode net performance.'] : [],
    next_actions: ['Compare this backtest against neighboring candidates before promotion.'],
    assistant_summary: {
      conclusion: (metrics.rank_ic || 0) > 0.03 ? 'Backtest quality is directionally positive.' : 'Backtest quality is still marginal.',
      conclusion_detail: `RankIC is ${metrics.rank_ic ?? '-'} and Sharpe is ${metrics.sharpe ?? '-'} in the selected backtest.`,
      risk: (metrics.turnover || 0) > 0.35 ? 'Turnover pressure is elevated.' : 'Turnover is not the dominant visible risk.',
      risk_detail: `Turnover is ${metrics.turnover ?? '-'}, which should be compared against peers before promotion.`,
      suspicion: 'This payload is a backtest-local fallback rather than a full factor report.',
      suspicion_detail: 'Use linked research-run analysis when available for a deeper factor workbench.',
      next_step: 'Compare this backtest against neighboring candidates before promotion.',
      next_step_detail: 'Use comparison and statistical tabs together before deciding.',
      confidence: (metrics.rank_ic || 0) > 0.03 ? 'mixed' : 'weak',
    },
    linked_contexts: {
      dataset_id: backtest.dataset_id || '',
      strategy_id: backtest.strategy_id || '',
      research_run_id: '',
      model_run_id: '',
      execution_plan_ids: [],
    },
    default_table_key: 'leaderboard',
  };
};

const choosePreferredContext = () => {
  const pool = selectedDatasetId.value
    ? contextOptions.value.filter((item) => !item.dataset_id || item.dataset_id === selectedDatasetId.value)
    : contextOptions.value;
  for (const type of defaultContextTypeOrder) {
    const match = pool.find((item) => item.type === type);
    if (match) {
      return match;
    }
  }
  return pool[0] || contextOptions.value[0] || null;
};

const ensureValidSelection = () => {
  if (!contextOptions.value.length) {
    selectedContextId.value = '';
    return;
  }
  const verification = contextOptions.value.find((item) => item.type === 'factor_verification');
  if (verification && selectedContextType.value === 'backtest') {
    selectedContextType.value = verification.type;
    selectedDatasetId.value = verification.dataset_id || '';
    selectedContextId.value = verification.id;
    return;
  }
  if (filteredContextOptions.value.some((item) => item.id === selectedContextId.value)) {
    return;
  }
  if (filteredContextOptions.value.length) {
    selectedContextId.value = filteredContextOptions.value[0].id;
    return;
  }
  const preferred = choosePreferredContext();
  if (!preferred) {
    selectedContextId.value = '';
    return;
  }
  selectedContextType.value = preferred.type;
  selectedDatasetId.value = preferred.dataset_id || '';
  selectedContextId.value = preferred.id;
};

const syncDrilldownSelection = () => {
  const defaultKey = activePayload.value?.default_table_key;
  if (defaultKey && activeTables.value.some((item) => item.key === defaultKey)) {
    selectedTableKey.value = defaultKey;
    return;
  }
  if (!activeTables.value.some((item) => item.key === selectedTableKey.value)) {
    selectedTableKey.value = activeTables.value[0]?.key || '';
  }
};

const activateLinkedAction = (action) => {
  if (action.action === 'dataset') {
    selectedDatasetId.value = action.datasetId || '';
    return;
  }
  selectedDatasetId.value = action.datasetId || '';
  selectedContextType.value = action.type;
  selectedContextId.value = action.id;
};

const loadContext = async () => {
  if (!selectedContext.value) return;
  loading.value = true;
  error.value = '';
  resetPayloads();
  try {
    const context = selectedContext.value;
    if (context.type === 'research_run') {
      await applyPayload('factor', () => loadOptionalCryptoObject(`/api/crypto/analysis/factor/${context.id}`));
      await applyPayload('statistical', () => loadOptionalCryptoObject(`/api/crypto/analysis/statistical/research_run/${context.id}`));
      activeTab.value = 'factor';
    } else if (context.type === 'model_run') {
      await applyPayload('model', () => loadOptionalCryptoObject(`/api/crypto/analysis/model/${context.id}`));
      await applyPayload('statistical', () => loadOptionalCryptoObject(`/api/crypto/analysis/statistical/model_run/${context.id}`));
      activeTab.value = 'model';
    } else if (context.type === 'strategy') {
      await applyPayload('strategy', () => loadOptionalCryptoObject(`/api/crypto/analysis/strategy/${context.id}`));
      activeTab.value = 'strategy';
    } else if (context.type === 'execution_plan') {
      await applyPayload('execution', () => loadOptionalCryptoObject(`/api/crypto/analysis/execution/${context.id}`));
      await applyPayload('statistical', () => loadOptionalCryptoObject(`/api/crypto/analysis/statistical/execution_plan/${context.id}`));
      activeTab.value = 'execution';
    } else if (context.type === 'backtest') {
      analysis.factor = localBacktestFactorPayload(props.backtests.find((item) => item.backtest_id === context.id));
      if (context.linkedStrategyId) {
        await applyPayload('strategy', () => loadOptionalCryptoObject(`/api/crypto/analysis/strategy/${context.linkedStrategyId}`));
      }
      await applyPayload('statistical', () => loadOptionalCryptoObject(`/api/crypto/analysis/statistical/backtest/${context.id}`));
      activeTab.value = 'factor';
    } else if (context.type === 'factor_verification') {
      await applyPayload('factor', () => loadOptionalCryptoObject(`/api/crypto/analysis/factor-verification/${context.id}`));
      activeTab.value = 'factor';
    }
    syncDrilldownSelection();
  } catch (err) {
    error.value = extractCryptoErrorMessage(err);
  } finally {
    loading.value = false;
  }
};

watch(contextOptions, () => {
  ensureValidSelection();
}, { immediate: true });

watch([selectedContextType, selectedDatasetId], () => {
  ensureValidSelection();
});

watch(selectedContext, () => {
  if (selectedContext.value) {
    loadContext();
  }
}, { immediate: true });

watch([activeTables, activeTab], () => {
  syncDrilldownSelection();
});

const formatValue = (value) => {
  if (value === null || value === undefined || value === '') return '-';
  if (typeof value === 'number') return Number.isInteger(value) ? String(value) : value.toFixed(6);
  return String(value);
};
</script>

<style scoped>
.analysis-workbench,.analysis-grid,.math-column,.intel-column,.panel-stack{display:grid;gap:.55rem}

.analysis-workbench{grid-template-columns:minmax(16rem,18rem) minmax(0,1fr);align-items:start}
.analysis-grid{grid-template-columns:minmax(0,1fr) minmax(20rem,22rem);align-items:start}
.control-panel{position:sticky;top:7.25rem;max-height:calc(100vh - 8rem);overflow:auto}

.control-panel,
.cockpit-panel {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: .68rem;
  display: grid;
  gap: .55rem;
}

.panel-header,
.chip-row,
.tab-row,
.table-key-row {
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
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--clinical-text-muted);
}

h2,
h3 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.selector-grid{display:grid;grid-template-columns:1fr;gap:.45rem}
.compact-stack{display:grid;grid-template-columns:1fr;justify-content:stretch}
.compact-stack .chip{justify-content:flex-start}

label {
  display: grid;
  gap: 0.25rem;
  color: var(--clinical-text-muted);
}

select,
button {
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius-sm);
  padding: 0.44rem 0.58rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  font-family: "Public Sans", sans-serif;
}

.tab-row button.active,
.table-key-row button.active {
  background: var(--clinical-primary);
  color: #fff;
}

.table-key-row{max-height:4.9rem;overflow:auto;justify-content:flex-start}
.table-key-row button{padding:.32rem .48rem;max-width:12rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

.linked-actions {
  display: flex;
  gap: 0.55rem;
  flex-wrap: wrap;
}

.linked-actions button {
  background: var(--clinical-surface-container);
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

.empty-state {
  display: grid;
  gap: 0.28rem;
  padding: 0.62rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.empty-state span {
  color: var(--clinical-text-muted);
}

.empty-state.danger {
  background: color-mix(in srgb, var(--clinical-danger) 10%, var(--clinical-surface-lowest));
}

.table-panel,.table-wrap{display:grid;gap:.48rem}

.table-head {
  display: flex;
  justify-content: space-between;
  gap: 0.6rem;
  align-items: center;
}

.table-why {
  margin: 0;
  color: var(--clinical-text-muted);
  font-size: 0.78rem;
  line-height: 1.35;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.78rem;
}

th,
td {
  padding: 0.38rem 0.46rem;
  text-align: left;
  border-bottom: 1px solid var(--clinical-ghost-border);
}

th {
  font-family: "Public Sans", sans-serif;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--clinical-text-muted);
}

td {
  color: var(--clinical-text);
}

@media (max-width: 1180px) {
  .analysis-workbench,
  .analysis-grid,
  .selector-grid {
    grid-template-columns: 1fr;
  }
  .control-panel{position:static;max-height:none}
}
</style>
