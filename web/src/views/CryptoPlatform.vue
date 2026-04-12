<template>
  <div class="crypto-platform crypto-platform-shell">
    <aside class="shell-sidebar">
      <div class="shell-brand">
        <p class="shell-brand-title">The Clinical Ledger</p>
        <p class="shell-brand-subtitle">Crypto Research OS</p>
        <p class="shell-version">status {{ healthStatusLabel }} / quota {{ quotaLabel }}</p>
      </div>

      <nav class="shell-nav">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="shell-nav-item"
          :class="{ active: activeTab === tab.key }"
          @click="switchTab(tab.key)"
        >
          <span class="shell-nav-item-main">
            <span class="material-symbols-outlined">{{ tab.icon }}</span>
            <span>{{ tab.shortLabel }}</span>
          </span>
          <span class="shell-nav-value">{{ navValue(tab.key) }}</span>
        </button>
      </nav>

      <div class="shell-meta">
        <div class="clinical-empty-note">provider {{ health?.env?.config?.provider || 'unknown' }}</div>
        <div class="clinical-empty-note">chat {{ health?.env?.config?.chat_model || 'unset' }}</div>
      </div>
    </aside>

    <div class="shell-main">
      <header class="shell-topbar">
        <div class="shell-topbar-left">
          <div>
            <p class="shell-topbar-title">{{ activeTabMeta?.label || 'Crypto Research OS' }}</p>
            <p class="shell-topbar-subtitle">{{ workspaceIntro }}</p>
          </div>
          <div class="shell-toolbar">
            <span class="chip" :class="tone(healthStatusLabel)">env {{ healthStatusLabel }}</span>
            <span class="chip" :class="tone(quotaLabel)">quota {{ quotaLabel }}</span>
            <span class="chip">datasets {{ datasets.length }}</span>
            <span class="chip">tasks {{ tasks.length }}</span>
          </div>
        </div>
        <div class="shell-topbar-right">
          <label class="shell-command">
            <span class="material-symbols-outlined">search</span>
            <input v-model="commandQuery" placeholder="Probe workspace state, model route, or dataset id..." />
          </label>
        </div>
      </header>

      <div class="shell-content clinical-scroll">
        <section class="terminal-workspace-bar">
          <div class="workspace-identity">
            <p class="eyebrow">Workspace</p>
            <h1>{{ activeTabMeta?.label || 'Crypto Research OS' }}</h1>
            <p>{{ workspaceIntro }}</p>
          </div>
          <div class="terminal-metric-strip">
            <article v-for="item in statusCards.slice(0, 4)" :key="item.label" class="terminal-metric">
              <span>{{ item.label }}</span>
              <strong>{{ item.value }}</strong>
              <small>{{ item.hint || 'active' }}</small>
            </article>
          </div>
          <div class="terminal-action-strip">
            <button :disabled="loading.refresh" @click="refreshAll">{{ loading.refresh ? 'Refreshing...' : 'Refresh' }}</button>
            <button class="ghost" :disabled="loading.probe" @click="probeAvailability">{{ loading.probe ? 'Probing...' : 'Probe' }}</button>
            <button class="ghost" :disabled="loading.dataset" @click="createDataset">{{ loading.dataset ? 'Creating...' : 'Dataset' }}</button>
          </div>
        </section>

        <section v-if="warnings.length" class="shell-banner"><strong>Load warnings</strong><span v-for="w in warnings" :key="w">{{ w }}</span></section>

    <DataCenterWorkspace
      v-if="activeTab === 'overview'"
      :data-form="dataForm"
      :loading="loading"
      :market-search="marketSearch"
      :market-type-options="marketTypeOptions"
      :data-type-options="dataTypeOptions"
      :paged-markets="pagedMarkets"
      :market-page="marketPage"
      :market-total-pages="marketTotalPages"
      :coverage="coverage"
      :health="health"
      :health-mode-label="healthModeLabel"
      :quota-label="quotaLabel"
      :health-status-label="healthStatusLabel"
      :health-issues="healthIssues"
      :backfill-plan="backfillPlan"
      :data-quality="dataQuality"
      :availability="availability"
      :datasets="datasets"
      :data-artifacts="dataArtifacts"
      :join-limited="joinLimited"
      :percent="percent"
      :format-date-time="formatDateTime"
      :format-range="formatRange"
      :coverage-class="coverageClass"
      @select-top-symbols="selectTopSymbols"
      @submit-backfill="submitBackfill"
      @create-backfill-plan="createBackfillPlan"
      @download-data="downloadData"
      @clean-data="cleanData"
      @toggle-symbol="toggleSymbol"
      @update:market-search="marketSearch = $event"
      @update:market-page="marketPage = $event"
      @promote-cleaned="promoteCleaned"
    />

    <ResearchSetupWorkspace
      v-if="activeTab === 'setup'"
      :research-form="researchForm"
      :datasets="datasets"
      :snapshot-lineage="snapshotLineage"
      :split-messages="splitMessages"
      :loading="loading"
      @create-research-run="createResearchRun"
    />

    <FactorLabWorkspace
      v-if="activeTab === 'factor'"
      :research-form="researchForm"
      :datasets="datasets"
      :research-runs="researchRuns"
      :backtests="backtests"
      :split-messages="splitMessages"
      :estimated-llm-calls="estimatedLlmCalls"
      :blocked="researchBlocked"
      :loading="loading"
      :format-metric="formatMetric"
      @create-research-run="createResearchRun"
    />

    <ModelLabWorkspace
      v-if="activeTab === 'model'"
      :model-form="modelForm"
      :datasets="datasets"
      :model-runs="modelRuns"
      :artifacts="modelSidecar.artifacts"
      :reports="modelSidecar.reports"
      :loading="loading"
      :blocked="modelBlocked"
      :model-endpoint-hint="modelEndpointHint"
      @create-model-run="createModelRun"
    />

    <PaperStudioWorkspace
      v-if="activeTab === 'paper'"
      :paper-form="paperForm"
      :datasets="datasets"
      :paper-jobs="paperJobs"
      :events="paperSidecar.events"
      :artifacts="paperSidecar.artifacts"
      :reports="paperSidecar.reports"
      :loading="loading"
      :blocked="paperBlocked"
      @create-paper-job="createPaperJob"
    />

    <IdeaStudioWorkspace
      v-if="activeTab === 'ideas'"
      :datasets="datasets"
      :jobs="ideaJobs"
      :candidates="ideaCandidates"
      :loading="loading"
      :tone="tone"
      @create-idea-job="createIdeaJob"
      @run-idea-job="runIdeaJob"
      @promote-candidate="promoteIdeaCandidate"
      @select-job="loadIdeaCandidates"
      @navigate-linked-run="navigateLinkedRun"
    />

    <MonitorWorkspace
      v-if="activeTab === 'monitor'"
      :research-runs="researchRuns"
      :model-runs="modelRuns"
      :paper-jobs="paperJobs"
      :research-sidecar="researchSidecar"
      :model-sidecar="modelSidecar"
      :paper-sidecar="paperSidecar"
      :tasks="tasks"
      :workers="workers"
      :format-date-time="formatDateTime"
      @refresh="refreshAll"
      @retry-task="retryTask"
      @resume-task="resumeTask"
    />

      <AnalysisWorkspace
        v-if="activeTab === 'analysis'"
        :backtests="backtests"
        :model-runs="modelRuns"
      :model-artifacts="modelSidecar.artifacts"
      :model-reports="modelSidecar.reports"
      :strategies="strategies"
      :approvals="approvals"
      :orders="orders"
      :positions="positions"
      :datasets="datasets"
      :paper-jobs="paperJobs"
      :comparisons="comparisons"
      :memos="memos"
        :analysis-artifacts="analysisArtifacts"
        :analysis-reports="analysisReports"
        :research-runs="researchRuns"
        :factor-verifications="factorVerifications"
        :statistical-payload="statisticalPayload"
        @create-comparison="createComparison"
        @create-memo="createMemo"
      @create-review="createReview"
      @shortlist="createShortlist"
      @create-session="createResearchSession"
    />

    <ExecutionWorkspace
      v-if="activeTab === 'execution'"
      :form="form"
      :loading="loading"
      :selected-strategy-id="selectedStrategyId"
      :strategies="strategies"
      :approvals="approvals"
      :execution-plans="executionPlans"
      :orders="orders"
      :positions="positions"
      :risk-events="riskEvents"
      :spot-testnet-form="spotTestnetForm"
      :testnet-form="testnetForm"
      :tone="tone"
      @register-strategy="registerStrategy"
      @run-backtest="runBacktest"
      @run-paper="runPaper"
      @run-testnet="runTestnet"
      @run-spot-demo="runSpotDemo"
      @run-spot-testnet="runSpotTestnet"
      @run-live="runLiveBatch"
      @set-kill-switch="setKillSwitch"
      @select-strategy="selectedStrategyId = $event"
      @approve="approveBatch"
      @reject="rejectApproval"
      @cancel-order="cancelOrder"
    />

    <section v-if="activeTab === 'settings'" class="grid single">
      <div class="panel main">
        <SystemSettings />
      </div>
    </section>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';
import { ElNotification } from 'element-plus';
import request from '../utils/request';
import { loadCryptoRunSidecar } from '../utils/cryptoApi';
import AnalysisWorkspace from '../components/crypto/AnalysisWorkspace.vue';
import DataCenterWorkspace from '../components/crypto/DataCenterWorkspace.vue';
import ExecutionWorkspace from '../components/crypto/ExecutionWorkspace.vue';
import FactorLabWorkspace from '../components/crypto/FactorLabWorkspace.vue';
import IdeaStudioWorkspace from '../components/crypto/IdeaStudioWorkspace.vue';
import ResearchSetupWorkspace from '../components/crypto/ResearchSetupWorkspace.vue';
import SystemSettings from '../components/crypto/SystemSettings.vue';
const tabs = [
  { key: 'overview', label: 'Overview / 总览', shortLabel: 'Data Center', icon: 'database' },
  { key: 'setup', label: 'Research Setup / 实验设计', shortLabel: 'Research Setup', icon: 'biotech' },
  { key: 'factor', label: 'Factor Lab / 因子工作台', shortLabel: 'Factor Lab', icon: 'science' },
  { key: 'model', label: 'Model Lab / 模型工作台', shortLabel: 'Model Lab', icon: 'model_training' },
  { key: 'paper', label: 'Paper Studio / 论文工作台', shortLabel: 'Paper Studio', icon: 'article' },
  { key: 'ideas', label: 'Idea Studio / 想法工坊', shortLabel: 'Idea Studio', icon: 'lightbulb' },
  { key: 'monitor', label: 'Loop Monitor / 研发追踪', shortLabel: 'Loop Monitor', icon: 'analytics' },
  { key: 'analysis', label: 'Analysis Lab / 结果分析', shortLabel: 'Analysis Lab', icon: 'insights' },
  { key: 'execution', label: 'Execution / 执行', shortLabel: 'Execution', icon: 'terminal' },
  { key: 'settings', label: 'System Settings / 系统配置', shortLabel: 'System Settings', icon: 'settings' },
];
const marketTypeOptions = [{ label: 'Spot', value: 'spot' }, { label: 'USDT-M Perp', value: 'usdt_m_perp' }, { label: 'COIN-M Perp', value: 'coin_m_perp' }];
const dataTypeOptions = ['bars', 'funding', 'open_interest', 'mark_price', 'premium_index', 'agg_trades', 'order_book_snapshot', 'long_short_ratio', 'taker_buy_sell', 'liquidation'];
const splitKeys = [{ key: 'train_range', label: 'Train / Mining' }, { key: 'valid_range', label: 'Validation' }, { key: 'test_range', label: 'Test / OOS' }];
const day = 24 * 60 * 60 * 1000;
const dateAgo = (days) => new Date(Date.now() - days * day).toISOString().slice(0, 10);
const initialTab = localStorage.getItem('cryptoPlatformActiveTab') || 'overview';
const activeTab = ref(tabs.some((tab) => tab.key === initialTab) ? initialTab : 'overview');
const commandQuery = ref('');
const snapshotLineage = ref({ nodes: [], edges: [] }); const statisticalPayload = ref({ status: 'insufficient_data' }); const markets = ref([]); const marketSearch = ref(''); const availability = ref([]); const coverage = ref({}); const health = ref({}); const datasets = ref([]); const dataQuality = ref([]); const dataArtifacts = ref([]); const backfillPlan = ref({}); const researchRuns = ref([]); const modelRuns = ref([]); const paperJobs = ref([]); const ideaJobs = ref([]); const ideaCandidates = ref([]); const strategies = ref([]); const backtests = ref([]); const executionPlans = ref([]); const approvals = ref([]); const orders = ref([]); const positions = ref([]); const tasks = ref([]); const workers = ref([]); const riskEvents = ref([]); const memos = ref([]); const comparisons = ref([]); const factorVerifications = ref([]); const warnings = ref([]);
const researchSidecar = reactive({ events: [], artifacts: [], reports: [] });
const modelSidecar = reactive({ events: [], artifacts: [], reports: [] });
const paperSidecar = reactive({ events: [], artifacts: [], reports: [] });
const selectedStrategyId = ref('');
const factorQuery = ref('');
const factorStatusFilter = ref('all');
const modelQuery = ref('');
const modelStatusFilter = ref('all');
const paperQuery = ref('');
const paperStatusFilter = ref('all');
const loading = reactive({ refresh: false, probe: false, dataset: false, backfill: false, research: false, model: false, paper: false, idea: false, strategy: false, backtest: false, testnet: false, spotDemo: false, spotTestnet: false, live: false, approve: '' });
const marketPage = ref(1); const factorPage = ref(1); const modelPage = ref(1); const paperPage = ref(1); const backtestPage = ref(1); const pageSize = 8;
const dataForm = reactive({ market_types: ['usdt_m_perp'], data_types: ['bars', 'funding', 'open_interest'], symbols: [], topN: 20, start: dateAgo(365), end: dateAgo(0) });
const researchForm = reactive({ dataset_id: '', loop_n: 10, embargo_days: 1, run_mode: 'offline_validation', budget_mode: 'low', max_llm_calls: 20, train_range: { start: dateAgo(365), end: dateAgo(240) }, valid_range: { start: dateAgo(238), end: dateAgo(120) }, test_range: { start: dateAgo(118), end: dateAgo(0) } });
const modelForm = reactive({ dataset_id: '', name: 'Crypto Alpha Model', version: 'v1', family: 'factor_forecast', target: 'next_return', horizon: '1d', feature_profile: 'factor_plus_market', budget_mode: 'low', note: '' });
const paperForm = reactive({ dataset_id: '', title: '', source_type: 'url', source: '', target: 'factor', budget_mode: 'low', note: '' });
const form = reactive({ name: 'Crypto Momentum Carry', version: 'v1', family: 'cross_sectional', portfolio_mode: 'market_neutral', code: '' });
const spotTestnetForm = reactive({ symbol: 'BTCUSDT', side: 'BUY', notional_usdt: 15, price_multiplier: 0.9 });
const testnetForm = reactive({ symbol: 'BTCUSDT', side: 'BUY', notional_usdt: 120, price_multiplier: 0.98 });
const apiGet = (path) => request({ url: path, method: 'get' });
const apiPost = (path, data) => request({ url: path, method: 'post', headers: { 'Content-Type': 'application/json' }, data });
const normalizeError = (error) => { const payload = error?.data || error?.response?.data || error; return payload?.detail?.errors?.length ? payload.detail.errors.join(' | ') : payload?.errors?.length ? payload.errors.join(' | ') : payload?.detail?.error || payload?.error || payload?.message || String(error); };
const requestOk = (response) => !(response && typeof response === 'object' && Number(response.status) >= 400);
const guarded = async (fn) => { try { return { ok: true, value: await fn() }; } catch (error) { return { ok: false, error }; } };
const runAction = async (key, fn, successTitle) => { loading[key] = true; try { const result = await fn(); if (successTitle) ElNotification({ type: 'success', title: successTitle, duration: 2400 }); return result; } catch (error) { ElNotification({ type: 'error', title: 'Request failed / 请求失败', message: normalizeError(error), duration: 4200 }); throw error; } finally { loading[key] = key === 'approve' ? '' : false; } };
const normalizeList = (payload, keys = []) => { if (Array.isArray(payload)) return payload; if (!payload || typeof payload !== 'object') return []; for (const key of keys) if (Array.isArray(payload[key])) return payload[key]; if (Array.isArray(payload.data)) return payload.data; if (Array.isArray(payload.items)) return payload.items; if (Array.isArray(payload.rows)) return payload.rows; return []; };
const normalizeObject = (payload) => { if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return {}; return payload.data && typeof payload.data === 'object' && !Array.isArray(payload.data) ? payload.data : payload; };
const mergeByKeys = (primary = [], secondary = [], keys = []) => { const map = new Map(); const push = (item) => { if (!item || typeof item !== 'object') return; const key = keys.map((field) => item[field]).find((value) => value !== undefined && value !== null && value !== ''); map.set(String(key != null ? key : JSON.stringify(item)), item); }; primary.forEach(push); secondary.forEach(push); return [...map.values()]; };
const formatMetric = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(4));
const metricWidth = (value) => `${Math.min(100, Math.max(4, Math.abs(Number(value || 0)) * 2000))}%`;
const percent = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : `${(Number(value) * 100).toFixed(1)}%`);
const formatDateTime = (value) => { if (!value) return '-'; const d = new Date(value); return Number.isNaN(d.getTime()) ? String(value) : d.toISOString().replace('T', ' ').slice(0, 19); };
const formatRange = (range) => (!range ? '-' : `${range.start || '-'} -> ${range.end || '-'}`);
const joinLimited = (value, limit = 4) => (!Array.isArray(value) || !value.length ? '-' : value.slice(0, limit).join(', '));
const tone = (status) => { const s = String(status || '').toLowerCase(); if (s.includes('ready') || ['completed', 'success', 'done', 'approved'].includes(s)) return 'success'; if (s.includes('waiting') || ['running', 'queued', 'pending'].includes(s)) return 'warn'; if (['failed', 'error', 'blocked', 'rate_limited'].includes(s)) return 'danger'; return 'neutral'; };
const factorRunKey = (r) => r.research_run_id || r.run_id || r.task_id || JSON.stringify(r); const modelRunKey = (r) => r.model_run_id || r.run_id || r.task_id || JSON.stringify(r); const paperJobKey = (r) => r.paper_job_id || r.run_id || r.task_id || JSON.stringify(r);
const factorRunTitle = (r) => r.name || r.strategy_name || r.research_run_id || r.run_id || 'Factor run'; const modelRunTitle = (r) => r.name || r.model_name || r.model_run_id || r.run_id || 'Model run'; const paperJobTitle = (r) => r.title || r.name || r.paper_job_id || r.run_id || 'Paper job';
const factorRunSummary = (r) => r.summary || r.description || r.hypothesis || r.note || 'Research loop summary will appear here.'; const modelRunSummary = (r) => r.summary || r.description || r.note || r.hypothesis || 'Model experiment summary will appear here.'; const paperJobSummary = (r) => r.summary || r.description || r.note || 'Paper extraction summary will appear here.';
const modelMetric = (r, fields) => formatMetric(fields.map((f) => r?.[f]).find((v) => v !== undefined && v !== null));
const defaultHealth = computed(() => normalizeObject(health.value));
const activeTabMeta = computed(() => tabs.find((tab) => tab.key === activeTab.value) || tabs[0]);
const workspaceIntroMap = {
  overview: 'Data governance, coverage, readiness, and quality control.',
  setup: 'Experimental design, split planning, dependencies, and runtime preview.',
  factor: 'Symbolic factors, proposal review, and orthogonalization diagnostics.',
  model: 'Model registry, residual diagnostics, and statistical stability checks.',
  paper: 'Paper ingestion, provenance, and proposal extraction.',
  ideas: 'Natural language hypotheses, candidates, and linked run tracking.',
  monitor: 'Task timelines, worker states, retries, and orchestration visibility.',
  analysis: 'Decision cockpit for diagnostics, comparisons, and reporting.',
  execution: 'Execution plans, approvals, risk gates, and kill-switch controls.',
  settings: 'System routing, environment verification, and credential management.',
};
const workspaceIntro = computed(() => workspaceIntroMap[activeTab.value] || 'Quant research operating system.');
const quotaLabel = computed(() => (defaultHealth.value.quota_safe === true ? 'safe' : defaultHealth.value.quota_safe === false ? 'constrained' : 'unknown'));
const healthModeLabel = computed(() => defaultHealth.value.env?.mode || defaultHealth.value.mode || 'offline-safe');
const healthStatusLabel = computed(() => defaultHealth.value.env?.status || defaultHealth.value.status || 'unknown');
const healthIssues = computed(() => [...(defaultHealth.value.env?.issues || []), ...(defaultHealth.value.issues || []), ...(defaultHealth.value.warnings || [])].filter(Boolean));
const modelEndpointHint = computed(() => (modelRuns.value.length ? 'model_runs loaded' : 'waiting for backend model_runs'));
const selectedDataset = computed(() => datasets.value.find((d) => d.dataset_id === researchForm.dataset_id) || null);
const latestResearchRunId = computed(() => researchRuns.value[0]?.research_run_id || researchRuns.value[0]?.run_id || researchRuns.value[0]?.task_id || '');
const latestModelRunId = computed(() => modelRuns.value[0]?.model_run_id || modelRuns.value[0]?.run_id || modelRuns.value[0]?.task_id || '');
const latestPaperJobId = computed(() => paperJobs.value[0]?.paper_job_id || paperJobs.value[0]?.run_id || paperJobs.value[0]?.task_id || '');
const analysisArtifacts = computed(() => [...researchSidecar.artifacts, ...modelSidecar.artifacts, ...paperSidecar.artifacts]);
const analysisReports = computed(() => [...researchSidecar.reports, ...modelSidecar.reports, ...paperSidecar.reports]);
const tradeHooks = computed(() => ([
  {
    title: 'Trade Quality',
    summary: 'Planned hook for fill quality, slippage, drift, and execution attribution. Current live counts come from the execution workspace.',
    counts: [`Orders ${orders.value.length}`, `Positions ${positions.value.length}`, `Approvals ${approvals.value.length}`],
    status: orders.value.length || positions.value.length ? 'data-ready' : 'waiting-for-execution-data',
  },
  {
    title: 'Regime Lab',
    summary: 'Planned hook for volatility, funding, and liquidity slicing. Dataset coverage and health snapshots are the current inputs.',
    counts: [`Datasets ${datasets.value.length}`, `Coverage ${percent(coverage.value.coverage_pct)}`, `Health ${healthStatusLabel.value}`],
    status: datasets.value.length ? 'data-ready' : 'waiting-for-datasets',
  },
  {
    title: 'Paper Provenance',
    summary: 'Planned hook for source tracking and paper traceability. Paper jobs, artifacts, and reports already provide the real backend data.',
    counts: [`Paper jobs ${paperJobs.value.length}`, `Reports ${analysisReports.value.length}`, `Artifacts ${analysisArtifacts.value.length}`],
    status: paperJobs.value.length || analysisReports.value.length ? 'data-ready' : 'waiting-for-paper-data',
  },
]));
const statusCards = computed(() => ([{ label: 'Research', value: researchRuns.value.length, hint: researchBlocked.value ? 'blocked' : 'ready', tone: researchBlocked.value ? 'danger' : 'success' }, { label: 'Model', value: modelRuns.value.length, hint: modelEndpointHint.value, tone: modelRuns.value.length ? 'success' : 'warn' }, { label: 'Paper', value: paperJobs.value.length, hint: 'paper to factor/model', tone: paperJobs.value.length ? 'success' : 'warn' }, { label: 'Datasets', value: datasets.value.length, hint: selectedDataset.value?.name || selectedDataset.value?.dataset_id || 'no dataset', tone: 'neutral' }, { label: 'Health', value: healthStatusLabel.value, hint: quotaLabel.value === 'safe' ? 'quota safe' : 'quota sensitive', tone: quotaLabel.value === 'safe' ? 'success' : 'warn' }]));
const marketSearchUpper = computed(() => marketSearch.value.trim().toUpperCase());
const filteredMarkets = computed(() => markets.value.filter((m) => dataForm.market_types.includes(m.market_type)).filter((m) => { const q = marketSearchUpper.value; return !q || `${m.symbol || ''} ${m.base_asset || ''} ${m.quote_asset || ''}`.toUpperCase().includes(q); }).slice(0, 500));
const pagedMarkets = computed(() => filteredMarkets.value.slice((marketPage.value - 1) * pageSize, marketPage.value * pageSize));
const marketTotalPages = computed(() => Math.max(1, Math.ceil(filteredMarkets.value.length / pageSize)));
const splitMessages = computed(() => { const msgs = []; const embargoMs = Number(researchForm.embargo_days || 0) * day; const ranges = [researchForm.train_range, researchForm.valid_range, researchForm.test_range]; ranges.forEach((r, i) => { if (!r.start || !r.end || Date.parse(r.start) >= Date.parse(r.end)) msgs.push(`${splitKeys[i].label} start must be before end.`); }); if (Date.parse(researchForm.train_range.end) + embargoMs >= Date.parse(researchForm.valid_range.start)) msgs.push('Train and validation overlap or violate embargo.'); if (Date.parse(researchForm.valid_range.end) + embargoMs >= Date.parse(researchForm.test_range.start)) msgs.push('Validation and test overlap or violate embargo.'); const ar = selectedDataset.value?.actual_range; if (ar?.start && ar?.end) { const start = Date.parse(ar.start); const end = Date.parse(ar.end); ranges.forEach((r, i) => { if (Date.parse(r.start) < start || Date.parse(r.end) > end) msgs.push(`${splitKeys[i].label} is outside dataset actual range.`); }); } else msgs.push('Select a dataset with a non-empty actual range.'); return msgs.length ? msgs : ['All ranges are non-overlapping and inside dataset coverage.']; });
const researchBlocked = computed(() => !researchForm.dataset_id || splitMessages.value.some((m) => !m.startsWith('All ranges')));
const estimatedLlmCalls = computed(() => Math.min(Number(researchForm.max_llm_calls || 100000), Number(researchForm.loop_n || 0) * ({ low: 8, balanced: 16, full: 24 }[researchForm.budget_mode] || 8)));
const factorRunsAll = computed(() => researchRuns.value.filter((r) => { const hay = `${factorRunKey(r)} ${r.status || ''} ${r.dataset_id || ''} ${r.name || ''}`.toLowerCase(); if (factorStatusFilter.value !== 'all' && String(r.status || '').toLowerCase() !== factorStatusFilter.value) return false; return !factorQuery.value.trim() || hay.includes(factorQuery.value.trim().toLowerCase()); }));
const modelRunsAll = computed(() => modelRuns.value.filter((r) => { const hay = `${modelRunKey(r)} ${r.status || ''} ${r.dataset_id || ''} ${r.name || ''}`.toLowerCase(); if (modelStatusFilter.value !== 'all' && String(r.status || '').toLowerCase() !== modelStatusFilter.value) return false; return !modelQuery.value.trim() || hay.includes(modelQuery.value.trim().toLowerCase()); }));
const paperJobsAll = computed(() => paperJobs.value.filter((r) => { const hay = `${paperJobKey(r)} ${r.status || ''} ${r.dataset_id || ''} ${r.title || ''}`.toLowerCase(); if (paperStatusFilter.value !== 'all' && String(r.status || '').toLowerCase() !== paperStatusFilter.value) return false; return !paperQuery.value.trim() || hay.includes(paperQuery.value.trim().toLowerCase()); }));
const pagedFactorRuns = computed(() => factorRunsAll.value.slice((factorPage.value - 1) * pageSize, factorPage.value * pageSize)); const factorTotalPages = computed(() => Math.max(1, Math.ceil(factorRunsAll.value.length / pageSize)));
const pagedModelRuns = computed(() => modelRunsAll.value.slice((modelPage.value - 1) * pageSize, modelPage.value * pageSize)); const modelTotalPages = computed(() => Math.max(1, Math.ceil(modelRunsAll.value.length / pageSize)));
const pagedPaperJobs = computed(() => paperJobsAll.value.slice((paperPage.value - 1) * pageSize, paperPage.value * pageSize)); const paperTotalPages = computed(() => Math.max(1, Math.ceil(paperJobsAll.value.length / pageSize)));
const pagedBacktests = computed(() => backtests.value.slice((backtestPage.value - 1) * pageSize, backtestPage.value * pageSize)); const backtestTotalPages = computed(() => Math.max(1, Math.ceil(backtests.value.length / pageSize)));
const modelBlocked = computed(() => !modelForm.dataset_id || !modelForm.name.trim() || splitMessages.value.some((m) => !m.startsWith('All ranges')));
const paperBlocked = computed(() => !paperForm.title.trim() || !paperForm.source.trim() || (paperForm.dataset_id ? splitMessages.value.some((m) => !m.startsWith('All ranges')) : false));
const coverageClass = (r) => { const pct = Number(r.coverage_pct || 0); if (!r.supported || pct === 0) return 'bad'; if (pct < 0.99) return 'partial'; return 'good'; };
const switchTab = (tab) => { activeTab.value = tab; localStorage.setItem('cryptoPlatformActiveTab', tab); };
const navValue = (tabKey) => ({
  overview: markets.value.length || 0,
  setup: datasets.value.length || 0,
  factor: researchRuns.value.length || 0,
  model: modelRuns.value.length || 0,
  paper: paperJobs.value.length || 0,
  ideas: ideaJobs.value.length || 0,
  monitor: tasks.value.length || 0,
  analysis: backtests.value.length || 0,
  execution: approvals.value.length || 0,
  settings: healthStatusLabel.value,
}[tabKey] ?? 0);
const toggleSymbol = (symbol) => { dataForm.symbols = dataForm.symbols.includes(symbol) ? dataForm.symbols.filter((x) => x !== symbol) : [...dataForm.symbols, symbol]; };
const selectTopSymbols = () => { dataForm.symbols = [...new Set(filteredMarkets.value.slice(0, Number(dataForm.topN || 20)).map((m) => m.symbol))]; };
const requestPayload = () => ({ market_types: dataForm.market_types, symbols: dataForm.symbols, data_types: dataForm.data_types, start: dataForm.start, end: dataForm.end, days: 365, async: false });
const probeAvailability = async () => { const result = await runAction('probe', () => apiPost('/api/crypto/data/availability/probe', requestPayload()), 'Availability probed / 可用期探测完成'); availability.value = normalizeList(result, ['availability', 'rows', 'items']); coverage.value = normalizeObject(result?.coverage || result); };
const createDataset = async () => { const result = await runAction('dataset', () => apiPost('/api/crypto/datasets', { ...requestPayload(), name: `Dataset ${new Date().toISOString().slice(0, 10)} ${dataForm.symbols.length} symbols` }), 'Dataset created / 数据集已创建'); const payload = normalizeObject(result); researchForm.dataset_id = payload.dataset_id || result?.dataset_id || researchForm.dataset_id; modelForm.dataset_id = modelForm.dataset_id || researchForm.dataset_id; paperForm.dataset_id = paperForm.dataset_id || researchForm.dataset_id; coverage.value = normalizeObject(payload.coverage_report || result?.coverage_report || result); await refreshAll(); };
const submitBackfill = async () => { const result = await runAction('backfill', () => apiPost('/api/crypto/data/backfills', { ...requestPayload(), async: true }), 'Backfill submitted / 数据回补已提交'); if (result?.task_id) ElNotification({ type: 'info', title: 'Task queued / 任务已入队', message: result.task_id, duration: 3200 }); await refreshAll(); };
const createBackfillPlan = async () => { backfillPlan.value = await runAction('backfill', () => apiPost('/api/crypto/data/backfill-plan', requestPayload()), 'Backfill plan created / 下载计划已创建'); await refreshAll(); };
const downloadData = async () => { await runAction('backfill', () => apiPost('/api/crypto/data/download', { ...requestPayload(), plan_id: backfillPlan.value.plan_id }), 'Data downloaded / 数据已下载'); await refreshAll(); };
const cleanData = async () => { await runAction('backfill', () => apiPost('/api/crypto/data/clean', { data_types: dataForm.data_types, plan_id: backfillPlan.value.plan_id }), 'Data cleaned / 数据已清洗'); await refreshAll(); };
const promoteCleaned = async (datasetId) => { await runAction('dataset', () => apiPost(`/api/crypto/datasets/${datasetId}/promote-cleaned`, { name: `Cleaned ${datasetId}` }), 'Cleaned data promoted / 清洗数据已晋级'); await refreshAll(); };
const createResearchRun = async () => { const dataset = selectedDataset.value; await runAction('research', () => apiPost('/api/crypto/research-runs', { dataset_id: researchForm.dataset_id, train_range: researchForm.train_range, valid_range: researchForm.valid_range, test_range: researchForm.test_range, embargo_days: researchForm.embargo_days, market_types: dataset?.market_types || dataForm.market_types, symbols: dataset?.symbols || dataForm.symbols, data_types: dataset?.data_types || dataForm.data_types, loop_n: researchForm.loop_n, run_mode: researchForm.run_mode, budget_mode: researchForm.budget_mode, max_llm_calls: researchForm.max_llm_calls }), 'Research run created / 因子研究已创建'); await refreshAll(); };
const createModelRun = async () => { const dataset = datasets.value.find((d) => d.dataset_id === modelForm.dataset_id) || selectedDataset.value; await runAction('model', () => apiPost('/api/crypto/model-runs', { dataset_id: modelForm.dataset_id, train_range: researchForm.train_range, valid_range: researchForm.valid_range, test_range: researchForm.test_range, embargo_days: researchForm.embargo_days, market_types: dataset?.market_types || dataForm.market_types, symbols: dataset?.symbols || dataForm.symbols, data_types: dataset?.data_types || dataForm.data_types, name: modelForm.name, version: modelForm.version, family: modelForm.family, target: modelForm.target, horizon: modelForm.horizon, feature_profile: modelForm.feature_profile, budget_mode: modelForm.budget_mode, note: modelForm.note }), 'Model run created / 模型任务已创建'); await refreshAll(); };
const createPaperJob = async () => { const source = paperForm.source.trim(); const isHttp = /^https?:\/\//i.test(source); await runAction('paper', () => apiPost('/api/crypto/paper-jobs', { dataset_id: paperForm.dataset_id, train_range: researchForm.train_range, valid_range: researchForm.valid_range, test_range: researchForm.test_range, embargo_days: researchForm.embargo_days, target_type: paperForm.target, source_type: paperForm.source_type, report_url: isHttp ? source : undefined, report_file_path: isHttp ? undefined : source, title: paperForm.title, budget_mode: paperForm.budget_mode, note: paperForm.note }), 'Paper job created / 论文任务已创建'); await refreshAll(); };
const registerStrategy = async () => { const result = await runAction('strategy', () => apiPost('/api/crypto/strategies', { name: form.name, version: form.version, code: form.code, signal_spec: { family: form.family, frequency: '15m', required_inputs: ['bars', 'funding', 'open_interest'], output_type: 'score', portfolio_mode: form.portfolio_mode } }), 'Strategy registered / 策略已注册'); selectedStrategyId.value = result?.strategy_id || selectedStrategyId.value; await refreshAll(); };
const runBacktest = async () => { await runAction('backtest', () => apiPost('/api/crypto/backtests', { strategy_id: selectedStrategyId.value, dataset_id: researchForm.dataset_id || undefined }), 'Backtest submitted / 回测已提交'); await refreshAll(); };
const runPaper = async () => { await runAction('paper', () => apiPost('/api/crypto/paper-runs', { strategy_id: selectedStrategyId.value, dataset_id: researchForm.dataset_id || undefined }), 'Paper run created / Paper 任务已创建'); await refreshAll(); };
const runTestnet = async () => { await runAction('testnet', () => apiPost('/api/crypto/testnet-runs', { symbol: testnetForm.symbol, side: testnetForm.side, notional_usdt: testnetForm.notional_usdt, price_multiplier: testnetForm.price_multiplier }), 'Futures demo plan created / Futures Demo 计划已创建'); await refreshAll(); };
const runSpotDemo = async () => { await runAction('spotDemo', () => apiPost('/api/crypto/spot-demo-runs', { strategy_id: selectedStrategyId.value, dataset_id: researchForm.dataset_id || undefined }), 'Spot demo run created / Spot Demo 任务已创建'); await refreshAll(); };
const runSpotTestnet = async () => { await runAction('spotTestnet', () => apiPost('/api/crypto/spot-testnet-runs', { symbol: spotTestnetForm.symbol, side: spotTestnetForm.side, notional_usdt: spotTestnetForm.notional_usdt, price_multiplier: spotTestnetForm.price_multiplier }), 'Spot testnet plan created / Spot Testnet 计划已创建'); await refreshAll(); };
const runLiveBatch = async () => { await runAction('live', () => apiPost('/api/crypto/live-runs', { strategy_id: selectedStrategyId.value, dataset_id: researchForm.dataset_id || undefined }), 'Live batch created / 实盘审批批次已创建'); await refreshAll(); };
const approveBatch = async (approvalId) => { loading.approve = approvalId; await runAction('approve', () => apiPost(`/api/crypto/approvals/${approvalId}/approve`, {}), 'Approval completed / 审批完成'); await refreshAll(); };
const rejectApproval = async (approvalId) => { await runAction('approve', () => apiPost(`/api/crypto/approvals/${approvalId}/reject`, {}), 'Approval rejected / 审批已拒绝'); await refreshAll(); };
const cancelOrder = async (orderId) => { await runAction('live', () => apiPost(`/api/crypto/orders/${orderId}/cancel`, {}), 'Cancel requested / 撤单已请求'); await refreshAll(); };
const retryTask = async (taskId) => { await runAction('refresh', () => apiPost(`/api/crypto/tasks/${taskId}/retry`, {}), 'Task retry queued / 重试已入队'); await refreshAll(); };
const resumeTask = async (taskId) => { await runAction('refresh', () => apiPost(`/api/crypto/tasks/${taskId}/resume`, {}), 'Task resume queued / 恢复已入队'); await refreshAll(); };
const setKillSwitch = async (status) => { await runAction('live', () => apiPost('/api/crypto/live/kill-switch', { status, reason: `UI ${status}` }), `Kill switch ${status}`); await refreshAll(); };
const createComparison = async (payload) => {
  await runAction('refresh', async () => {
    await apiPost('/api/crypto/comparisons', payload);
    comparisons.value = await fetchSection('/api/crypto/comparisons', ['comparisons']);
  }, 'Comparison created / 对比已创建');
};
const createMemo = async (payload) => { const result = await runAction('refresh', () => apiPost('/api/crypto/memos', payload), 'Memo saved / 备忘已保存'); memos.value = [result, ...memos.value]; };
const createReview = async (payload) => { await runAction('refresh', () => apiPost('/api/crypto/reviews', payload), 'Review saved / 评审已保存'); };
const createShortlist = async (payload) => { await runAction('refresh', () => apiPost('/api/crypto/shortlists', payload), 'Shortlisted / 已加入候选'); };
const createResearchSession = async (payload) => { await runAction('refresh', () => apiPost('/api/crypto/research-sessions', payload), 'Session created / 研究会话已创建'); };
const createIdeaJob = async (payload) => { const result = await runAction('idea', () => apiPost('/api/crypto/idea-jobs', payload), 'Idea job created / 想法任务已创建'); ideaJobs.value = [result, ...ideaJobs.value]; await refreshAll(); };
const runIdeaJob = async (ideaJobId) => { const result = await runAction('idea', () => apiPost(`/api/crypto/idea-jobs/${ideaJobId}/run`, {}), 'Idea loop completed / 想法循环完成'); ideaCandidates.value = result.candidates || []; await refreshAll(); };
const loadIdeaCandidates = async (ideaJobId) => { ideaCandidates.value = await fetchSection(`/api/crypto/idea-jobs/${ideaJobId}/candidates`, ['idea_candidates']); };
const promoteIdeaCandidate = async ({ ideaJobId, candidateId }) => { await runAction('idea', () => apiPost(`/api/crypto/idea-jobs/${ideaJobId}/candidates/${candidateId}/promote`, {}), 'Candidate promoted / 候选已晋级'); await loadIdeaCandidates(ideaJobId); };
const navigateLinkedRun = async ({ tab, ownerType, ownerId }) => {
  if (ownerType && ownerId) {
    try {
      statisticalPayload.value = normalizeObject(await apiGet(`/api/crypto/analysis/statistical/${ownerType}/${ownerId}`));
    } catch (_) {
      statisticalPayload.value = { status: 'insufficient_data' };
    }
  }
  if (tab) switchTab(tab);
};
const fetchSection = async (path, keys = []) => { const response = await apiGet(path); if (!requestOk(response)) return []; return normalizeList(response, keys); };
const refreshAll = async () => {
  await runAction('refresh', async () => {
    warnings.value = [];

    const loaders = {
      markets: () => fetchSection('/api/crypto/markets', ['markets']),
      datasets: () => fetchSection('/api/crypto/datasets', ['datasets']),
      dataQuality: () => fetchSection('/api/crypto/data/quality', ['quality_reports']),
      dataArtifacts: () => fetchSection('/api/crypto/data/artifacts', ['artifacts']),
      researchRuns: () => fetchSection('/api/crypto/research-runs', ['research_runs']),
      modelRuns: () => fetchSection('/api/crypto/model-runs', ['model_runs']),
      paperJobs: () => fetchSection('/api/crypto/paper-jobs', ['paper_jobs']),
      ideaJobs: () => fetchSection('/api/crypto/idea-jobs', ['idea_jobs']),
      strategies: () => fetchSection('/api/crypto/strategies', ['strategies']),
      backtests: () => fetchSection('/api/crypto/backtests', ['backtests']),
      executionPlans: () => fetchSection('/api/crypto/execution-plans', ['execution_plans']),
      approvals: () => fetchSection('/api/crypto/approvals', ['approvals']),
      orders: () => fetchSection('/api/crypto/orders', ['orders']),
      positions: () => fetchSection('/api/crypto/positions', ['positions']),
      tasks: () => fetchSection('/api/crypto/tasks', ['tasks']),
      workers: () => fetchSection('/api/crypto/workers', ['workers']),
        riskEvents: () => fetchSection('/api/crypto/risk/events', ['risk_events']),
        memos: () => fetchSection('/api/crypto/memos', ['memos']),
        comparisons: () => fetchSection('/api/crypto/comparisons', ['comparisons']),
        factorVerifications: () => fetchSection('/api/crypto/factor-verifications', ['factor_verifications']),
        health: async () => {
        const response = await apiGet('/api/crypto/health');
        if (!requestOk(response)) throw new Error(normalizeError(response));
        return normalizeObject(response);
      },
    };

    const results = await Promise.all(
      Object.entries(loaders).map(async ([key, loader]) => [key, await guarded(loader)]),
    );
    const map = Object.fromEntries(results);

    markets.value = map.markets.ok ? map.markets.value : [];
    datasets.value = map.datasets.ok ? map.datasets.value : [];
    dataQuality.value = map.dataQuality.ok ? map.dataQuality.value : [];
    dataArtifacts.value = map.dataArtifacts.ok ? map.dataArtifacts.value : [];
    researchRuns.value = mergeByKeys(
      map.researchRuns.ok ? map.researchRuns.value : [],
      normalizeList(map.health.ok ? map.health.value : health.value, ['research_runs']),
      ['research_run_id', 'run_id', 'task_id', 'id'],
    );
    modelRuns.value = mergeByKeys(
      map.modelRuns.ok ? map.modelRuns.value : [],
      normalizeList(map.health.ok ? map.health.value : health.value, ['model_runs']),
      ['model_run_id', 'run_id', 'task_id', 'id'],
    );
    paperJobs.value = mergeByKeys(
      map.paperJobs.ok ? map.paperJobs.value : [],
      normalizeList(map.health.ok ? map.health.value : health.value, ['paper_jobs']),
      ['paper_job_id', 'run_id', 'task_id', 'id'],
    );
    ideaJobs.value = map.ideaJobs.ok ? map.ideaJobs.value : [];
    strategies.value = map.strategies.ok ? map.strategies.value : [];
    backtests.value = map.backtests.ok ? map.backtests.value : [];
    executionPlans.value = map.executionPlans.ok ? map.executionPlans.value : [];
    approvals.value = map.approvals.ok ? map.approvals.value : [];
    orders.value = map.orders.ok ? map.orders.value : [];
    positions.value = map.positions.ok ? map.positions.value : [];
    tasks.value = map.tasks.ok ? map.tasks.value : [];
    workers.value = map.workers.ok ? map.workers.value : [];
      riskEvents.value = map.riskEvents.ok ? map.riskEvents.value : [];
      memos.value = map.memos.ok ? map.memos.value : [];
      comparisons.value = map.comparisons.ok ? map.comparisons.value : [];
      factorVerifications.value = map.factorVerifications.ok ? map.factorVerifications.value : [];
      health.value = map.health.ok ? map.health.value : {};
    warnings.value = results.filter(([, outcome]) => !outcome.ok).map(([key, outcome]) => `${key}: ${normalizeError(outcome.error)}`);

    await Promise.all([
      (async () => {
        const sidecar = await loadCryptoRunSidecar({ routeBase: 'research-runs', ownerType: 'research_run', ownerId: latestResearchRunId.value });
        researchSidecar.events = sidecar.events;
        researchSidecar.artifacts = sidecar.artifacts;
        researchSidecar.reports = sidecar.reports;
      })(),
      (async () => {
        const sidecar = await loadCryptoRunSidecar({ routeBase: 'model-runs', ownerType: 'model_run', ownerId: latestModelRunId.value });
        modelSidecar.events = sidecar.events;
        modelSidecar.artifacts = sidecar.artifacts;
        modelSidecar.reports = sidecar.reports;
      })(),
      (async () => {
        const sidecar = await loadCryptoRunSidecar({ routeBase: 'paper-jobs', ownerType: 'paper_job', ownerId: latestPaperJobId.value });
        paperSidecar.events = sidecar.events;
        paperSidecar.artifacts = sidecar.artifacts;
        paperSidecar.reports = sidecar.reports;
      })(),
    ]);
  });

  if (!researchForm.dataset_id && datasets.value.length) researchForm.dataset_id = datasets.value[0].dataset_id;
  if (!modelForm.dataset_id && researchForm.dataset_id) modelForm.dataset_id = researchForm.dataset_id;
  if (!paperForm.dataset_id && researchForm.dataset_id) paperForm.dataset_id = researchForm.dataset_id;
  if (researchForm.dataset_id) {
    try { snapshotLineage.value = normalizeObject(await apiGet(`/api/crypto/data/snapshot-lineage/${researchForm.dataset_id}`)); } catch (_) { snapshotLineage.value = { nodes: [], edges: [] }; }
  }
  const latestBacktestId = backtests.value[0]?.backtest_id;
  if (latestBacktestId) {
    try { statisticalPayload.value = normalizeObject(await apiGet(`/api/crypto/analysis/statistical/backtest/${latestBacktestId}`)); } catch (_) { statisticalPayload.value = { status: 'insufficient_data' }; }
  }
if (!selectedStrategyId.value && strategies.value.length) selectedStrategyId.value = strategies.value[0].strategy_id;
  if (!dataForm.symbols.length) selectTopSymbols();
  if (activeTab.value === 'overview' && researchRuns.value.length) switchTab('factor');
};

onMounted(refreshAll);
</script>
<style scoped lang="scss">
.crypto-platform {
  min-height: calc(100vh - 3rem);
}

.shell-summary-card {
  padding: 1rem;
  display: grid;
  gap: 0.75rem;
}

.shell-summary-card h1 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  font-size: 2rem;
  font-weight: 900;
  letter-spacing: -0.04em;
  color: var(--clinical-primary);
}

.hero-desc {
  margin: 0;
  max-width: 56rem;
  color: var(--clinical-text-muted);
  line-height: 1.7;
}

.eyebrow {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  font-size: 0.7rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--clinical-text-muted);
}
</style>
