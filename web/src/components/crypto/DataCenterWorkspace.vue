<template>
  <section class="data-center">
    <div class="main-lane">
      <section class="summary-strip">
        <article class="summary-card">
          <span class="summary-label">Selected symbols</span>
          <strong class="summary-value mono">{{ dataForm.symbols.length }}</strong>
          <small>{{ joinLimited(dataForm.symbols, 5) }}</small>
        </article>
        <article class="summary-card">
          <span class="summary-label">Coverage</span>
          <strong class="summary-value mono">{{ percent(coverage.coverage_pct) }}</strong>
          <small>{{ formatRange(coverage.actual_range) }}</small>
        </article>
        <article class="summary-card">
          <span class="summary-label">Quality reports</span>
          <strong class="summary-value mono">{{ dataQuality.length }}</strong>
          <small>{{ dataArtifacts.length }} data artifacts</small>
        </article>
        <article class="summary-card">
          <span class="summary-label">Health</span>
          <strong class="summary-value mono">{{ healthStatusLabel }}</strong>
          <small>quota {{ quotaLabel }} / mode {{ healthModeLabel }}</small>
        </article>
      </section>

      <section class="control-matrix">
        <header class="panel-header">
          <div>
            <p class="eyebrow">Data Governance Center</p>
            <h2>Market Selection, Backfill, and Quality Control</h2>
          </div>
          <div class="header-actions">
            <button @click="$emit('select-top-symbols')">Top {{ dataForm.topN }}</button>
            <button :disabled="loading.backfill" @click="$emit('submit-backfill')">
              {{ loading.backfill ? 'Submitting...' : 'Backfill / Queue' }}
            </button>
            <button class="ghost" :disabled="loading.backfill" @click="$emit('create-backfill-plan')">Plan</button>
            <button class="ghost" :disabled="loading.backfill" @click="$emit('download-data')">Download</button>
            <button class="ghost" :disabled="loading.backfill" @click="$emit('clean-data')">Clean</button>
          </div>
        </header>

        <div class="filters-grid">
          <label>
            Search
            <input :value="marketSearch" placeholder="BTC, ETH, USDT" @input="$emit('update:market-search', $event.target.value)" />
          </label>
          <label>
            Top N
            <input v-model.number="dataForm.topN" type="number" min="1" max="500" />
          </label>
          <label>
            Start
            <input v-model="dataForm.start" type="date" />
          </label>
          <label>
            End
            <input v-model="dataForm.end" type="date" />
          </label>
        </div>

        <div class="chip-groups">
          <div class="chip-group">
            <strong>Markets</strong>
            <label v-for="market in marketTypeOptions" :key="market.value" class="selector-chip">
              <input v-model="dataForm.market_types" type="checkbox" :value="market.value" />
              <span>{{ market.label }}</span>
            </label>
          </div>
          <div class="chip-group">
            <strong>Data types</strong>
            <label v-for="dataType in dataTypeOptions" :key="dataType" class="selector-chip">
              <input v-model="dataForm.data_types" type="checkbox" :value="dataType" />
              <span>{{ dataType }}</span>
            </label>
          </div>
        </div>

        <section class="market-table-block">
          <header class="table-head">
            <div>
              <p class="eyebrow">Registry</p>
              <h3>Market Availability Registry</h3>
            </div>
            <div class="table-meta">
              <span class="chip">page {{ marketPage }}/{{ marketTotalPages }}</span>
              <span class="chip">{{ pagedMarkets.length }} rows</span>
            </div>
          </header>
          <div class="market-table clinical-scroll">
            <div class="table-row head">
              <span></span>
              <span>Symbol</span>
              <span>Market</span>
              <span>Quote</span>
              <span>Status</span>
              <span>Capabilities</span>
            </div>
            <label
              v-for="market in pagedMarkets"
              :key="market.instrument_id || `${market.market_type}-${market.symbol}`"
              class="table-row"
              :class="{ selected: dataForm.symbols.includes(market.symbol) }"
            >
              <input
                type="checkbox"
                :checked="dataForm.symbols.includes(market.symbol)"
                @change="$emit('toggle-symbol', market.symbol)"
              />
              <span class="mono">{{ market.symbol }}</span>
              <span>{{ market.market_type }}</span>
              <span>{{ market.quote_asset || '-' }}</span>
              <span>{{ market.status || '-' }}</span>
              <span>{{ joinLimited(market.data_capabilities) }}</span>
            </label>
            <div v-if="!pagedMarkets.length" class="empty-state">
              <strong>No market rows</strong>
              <span>Adjust filters or probe availability first.</span>
            </div>
          </div>
          <div class="pager">
            <button class="ghost" :disabled="marketPage <= 1" @click="$emit('update:market-page', marketPage - 1)">Prev</button>
            <span class="mono">{{ marketPage }} / {{ marketTotalPages }}</span>
            <button class="ghost" :disabled="marketPage >= marketTotalPages" @click="$emit('update:market-page', marketPage + 1)">Next</button>
          </div>
        </section>

        <section class="ops-grid">
          <article class="ops-card">
            <header class="ops-head">
              <div>
                <p class="eyebrow">Governance Summary</p>
                <h3>Coverage and Health</h3>
              </div>
              <span class="chip">{{ percent(coverage.coverage_pct) }}</span>
            </header>
            <div class="ops-metrics">
              <div class="metric-cell"><span>Actual start</span><strong class="mono">{{ coverage.actual_range?.start || '-' }}</strong></div>
              <div class="metric-cell"><span>Actual end</span><strong class="mono">{{ coverage.actual_range?.end || '-' }}</strong></div>
              <div class="metric-cell"><span>Mode</span><strong>{{ healthModeLabel }}</strong></div>
              <div class="metric-cell"><span>Updated</span><strong class="mono">{{ formatDateTime(health.last_updated_at || health.updated_at) }}</strong></div>
            </div>
            <div v-if="coverage.warnings?.length || healthIssues.length" class="notes-stack">
              <div v-for="warning in coverage.warnings || []" :key="warning" class="note warn">{{ warning }}</div>
              <div v-for="issue in healthIssues" :key="issue" class="note danger">{{ issue }}</div>
            </div>
          </article>

          <article class="ops-card">
            <header class="ops-head">
              <div>
                <p class="eyebrow">Operations Matrix</p>
                <h3>Backfill Plan</h3>
              </div>
              <span class="chip">{{ backfillPlan.plan_id || 'no-plan' }}</span>
            </header>
            <div class="ops-metrics">
              <div class="metric-cell"><span>Chunks</span><strong class="mono">{{ backfillPlan.chunks?.length || 0 }}</strong></div>
              <div class="metric-cell"><span>Tiers</span><strong>{{ backfillPlan.tiers?.join(', ') || '-' }}</strong></div>
              <div class="metric-cell"><span>Warnings</span><strong class="mono">{{ backfillPlan.warnings?.length || 0 }}</strong></div>
              <div class="metric-cell"><span>Artifacts</span><strong class="mono">{{ dataArtifacts.length }}</strong></div>
            </div>
            <div v-if="backfillPlan.warnings?.length" class="notes-stack">
              <div v-for="warning in backfillPlan.warnings" :key="warning" class="note warn">{{ warning }}</div>
            </div>
          </article>
        </section>
      </section>
    </div>

    <aside class="governance-rail">
      <section class="rail-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Monitoring Rail</p>
            <h3>Coverage Heatmap</h3>
          </div>
        </header>
        <div class="heatmap-grid">
          <article
            v-for="row in availability"
            :key="`${row.market_type || 'm'}-${row.symbol}-${row.data_type}`"
            class="heat-cell"
            :class="coverageClass(row)"
          >
            <strong>{{ row.symbol }}</strong>
            <span>{{ row.data_type }}</span>
            <small class="mono">{{ percent(row.coverage_pct) }}</small>
          </article>
          <div v-if="!availability.length" class="empty-state compact">
            <strong>No coverage rows</strong>
            <span>Run probe to populate the matrix.</span>
          </div>
        </div>
      </section>

      <section class="rail-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Datasets</p>
            <h3>Snapshot Registry</h3>
          </div>
        </header>
        <div class="stack-list">
          <article v-for="dataset in datasets.slice(0, 6)" :key="dataset.dataset_id" class="stack-item">
            <strong class="two-line-clamp">{{ dataset.name || dataset.dataset_id }}</strong>
            <span>{{ dataset.market_types?.join(', ') || '-' }}</span>
            <small class="mono truncate-id">{{ formatRange(dataset.actual_range) }}</small>
            <button class="ghost compact-button" @click="$emit('promote-cleaned', dataset.dataset_id)">Promote Cleaned</button>
          </article>
          <div v-if="!datasets.length" class="empty-state compact">
            <strong>No datasets</strong>
            <span>Create a dataset after probing and backfilling.</span>
          </div>
        </div>
      </section>

      <section class="rail-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Artifacts</p>
            <h3>Data Artifact Ledger</h3>
          </div>
        </header>
        <div class="stack-list">
          <article v-for="artifact in dataArtifacts.slice(0, 8)" :key="artifact.artifact_id" class="stack-item">
            <strong>{{ artifact.artifact_type }}</strong>
            <small class="mono truncate-id" :title="artifact.uri">{{ artifact.uri }}</small>
          </article>
          <div v-if="!dataArtifacts.length" class="empty-state compact">
            <strong>No data artifacts</strong>
            <span>Artifacts appear after download and clean stages.</span>
          </div>
        </div>
      </section>

      <section class="rail-panel">
        <DataQualityPanel :reports="dataQuality" :limit="6" />
      </section>
    </aside>
  </section>
</template>

<script setup>
import DataQualityPanel from './DataQualityPanel.vue';

defineProps({
  dataForm: { type: Object, required: true },
  loading: { type: Object, required: true },
  marketSearch: { type: String, default: '' },
  marketTypeOptions: { type: Array, default: () => [] },
  dataTypeOptions: { type: Array, default: () => [] },
  pagedMarkets: { type: Array, default: () => [] },
  marketPage: { type: Number, default: 1 },
  marketTotalPages: { type: Number, default: 1 },
  coverage: { type: Object, default: () => ({}) },
  health: { type: Object, default: () => ({}) },
  healthModeLabel: { type: String, default: '-' },
  quotaLabel: { type: String, default: '-' },
  healthStatusLabel: { type: String, default: '-' },
  healthIssues: { type: Array, default: () => [] },
  backfillPlan: { type: Object, default: () => ({}) },
  dataQuality: { type: Array, default: () => [] },
  availability: { type: Array, default: () => [] },
  datasets: { type: Array, default: () => [] },
  dataArtifacts: { type: Array, default: () => [] },
  joinLimited: { type: Function, required: true },
  percent: { type: Function, required: true },
  formatDateTime: { type: Function, required: true },
  formatRange: { type: Function, required: true },
  coverageClass: { type: Function, required: true },
});

defineEmits([
  'select-top-symbols',
  'submit-backfill',
  'create-backfill-plan',
  'download-data',
  'clean-data',
  'toggle-symbol',
  'update:market-search',
  'update:market-page',
  'promote-cleaned',
]);
</script>

<style scoped>
.data-center {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(20rem, 22rem);
  gap: 0.55rem;
  align-items: start;
}

.main-lane,
.governance-rail,
.control-matrix,
.ops-grid,
.stack-list {
  display: grid;
  gap: 0.55rem;
}

.summary-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.42rem;
}

.summary-card,
.control-matrix,
.ops-card,
.rail-panel,
.market-table-block {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: 0.68rem;
}

.summary-card {
  background: var(--clinical-surface-lowest);
  border: 1px solid var(--clinical-ghost-border);
  display: grid;
  gap: 0.35rem;
}

.summary-label,
.eyebrow,
.table-head h3,
.panel-header h2,
.panel-header h3,
.ops-head h3 {
  font-family: "Public Sans", sans-serif;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.summary-label,
.eyebrow {
  font-size: 0.68rem;
  color: var(--clinical-text-muted);
  font-weight: 800;
}

.summary-value,
.mono {
  font-family: "JetBrains Mono", monospace;
}

.summary-value {
  font-size: 1.25rem;
  color: var(--clinical-primary);
}

.summary-card small,
.metric-cell span,
.metric-cell strong,
.stack-item span,
.stack-item small,
.heat-cell span,
.heat-cell small,
.empty-state span {
  color: var(--clinical-text-muted);
}

.panel-header,
.header-actions,
.chip-groups,
.chip-group,
.table-head,
.table-meta,
.ops-head {
  display: flex;
  gap: 0.75rem;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
}

.panel-header h2,
.panel-header h3,
.ops-head h3,
.table-head h3 {
  margin: 0;
  color: var(--clinical-primary);
  font-size: 0.95rem;
  font-weight: 900;
}

.filters-grid{display:grid;grid-template-columns:1.2fr .55fr .7fr .7fr;gap:.42rem}

.filters-grid label,
.chip-group strong {
  color: var(--clinical-text-muted);
}

.chip-groups{display:grid;grid-template-columns:.9fr 1.5fr;gap:.42rem}
.chip-group{justify-content:flex-start;display:flex;gap:.35rem;flex-wrap:wrap;align-items:center}

.selector-chip,
.chip {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.22rem 0.42rem;
  background: var(--clinical-surface-lowest);
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius-sm);
  font-size: 0.7rem;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.market-table{display:grid;gap:.08rem;max-height:25rem;overflow:auto}

.table-row {
  display: grid;
  grid-template-columns: 1.75rem 1.2fr 0.9fr 0.7fr 0.8fr 1.5fr;
  gap: 0.45rem;
  align-items: center;
  background: var(--clinical-surface-lowest);
  padding: 0.46rem 0.55rem;
  font-size: 0.78rem;
}

.table-row.head {
  background: transparent;
  color: var(--clinical-text-muted);
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.table-row.selected,
.table-row:hover {
  background: var(--clinical-surface-highest);
}

.pager {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.65rem;
}

.ops-grid{grid-template-columns:repeat(2,minmax(0,1fr))}

.ops-card {
  display: grid;
  gap: 0.48rem;
}

.ops-metrics {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.42rem;
}

.metric-cell {
  display: grid;
  gap: 0.15rem;
  padding: 0.48rem 0.58rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.metric-cell strong {
  color: var(--clinical-primary);
}

.notes-stack {
  display: grid;
  gap: 0.45rem;
}

.note {
  padding: 0.6rem 0.7rem;
  border-radius: var(--clinical-radius-sm);
  font-size: 0.82rem;
}

.note.warn {
  background: rgba(245, 158, 11, 0.12);
  color: var(--clinical-warning);
}

.note.danger {
  background: rgba(239, 68, 68, 0.08);
  color: var(--clinical-danger);
}

.heatmap-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(7.2rem,1fr));gap:.35rem;max-height:13rem;overflow:auto}

.heat-cell {
  display: grid;
  gap: 0.2rem;
  padding: 0.48rem;
  border-radius: var(--clinical-radius-sm);
  background: var(--clinical-surface-lowest);
}

.heat-cell strong,
.stack-item strong {
  color: var(--clinical-text);
}

.stack-item {
  display: grid;
  gap: 0.22rem;
  padding: 0.5rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.compact-button {
  width: fit-content;
}

.break {
  word-break: break-all;
}

.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.58rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.empty-state.compact {
  padding: 0.75rem;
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
  padding: 0.46rem 0.66rem;
}

button.ghost {
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  border: 1px solid var(--clinical-ghost-border);
}

button:disabled {
  opacity: 0.45;
}

@media (max-width: 1280px) {
  .data-center {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 900px) {
  .summary-strip,
  .filters-grid,
  .ops-grid,
  .ops-metrics,
  .table-row {
    grid-template-columns: 1fr;
  }
}
</style>
