<template>
  <section class="execution-cockpit">
    <div class="main-column">
      <section class="control-panel">
        <header class="panel-header">
          <div>
            <p class="eyebrow">Execution Control</p>
            <h2>Strategy Registration, Mode Selection, and Order Orchestration</h2>
          </div>
          <div class="mode-ribbon">
            <span class="mode-chip">paper</span>
            <span class="mode-chip">spot demo</span>
            <span class="mode-chip">spot testnet</span>
            <span class="mode-chip">testnet</span>
            <span class="mode-chip danger">live gated</span>
          </div>
        </header>

        <div class="form-grid three">
          <label>Name<input v-model="form.name" /></label>
          <label>Version<input v-model="form.version" /></label>
          <label>Family<select v-model="form.family"><option value="cross_sectional">cross_sectional</option><option value="time_series">time_series</option><option value="microstructure">microstructure</option></select></label>
          <label>Portfolio mode<select v-model="form.portfolio_mode"><option value="market_neutral">market_neutral</option><option value="long_only">long_only</option></select></label>
        </div>

        <textarea v-model="form.code" rows="6" placeholder="Optional strategy code implementing generate_signal(context)" />

        <div class="action-grid primary-actions">
          <button :disabled="loading.strategy" @click="$emit('register-strategy')">{{ loading.strategy ? 'Registering...' : 'Register Strategy' }}</button>
          <button :disabled="!selectedStrategyId || loading.backtest" @click="$emit('run-backtest')">{{ loading.backtest ? 'Running...' : 'Run Backtest' }}</button>
          <button :disabled="!selectedStrategyId || loading.paper" @click="$emit('run-paper')">{{ loading.paper ? 'Running...' : 'Paper Execution' }}</button>
          <button :disabled="!selectedStrategyId || loading.spotDemo" @click="$emit('run-spot-demo')">{{ loading.spotDemo ? 'Creating...' : 'Spot Demo Plan' }}</button>
        </div>

        <details class="terminal-details" open>
          <summary>Test Channels</summary>
          <div class="action-grid compact-actions">
          <button :disabled="loading.spotTestnet" @click="$emit('run-spot-testnet')">{{ loading.spotTestnet ? 'Creating...' : 'Spot Testnet Plan' }}</button>
          <button :disabled="loading.testnet" @click="$emit('run-testnet')">{{ loading.testnet ? 'Creating...' : 'Futures Demo Plan' }}</button>
          </div>
          <div class="spot-testnet-form">
            <label>Spot symbol<input v-model="spotTestnetForm.symbol" class="mono" placeholder="BTCUSDT" /></label>
            <label>Side<select v-model="spotTestnetForm.side"><option value="BUY">BUY</option><option value="SELL">SELL</option></select></label>
            <label>Notional<input v-model.number="spotTestnetForm.notional_usdt" type="number" min="5" step="0.1" class="mono" /></label>
            <label>Multiplier<input v-model.number="spotTestnetForm.price_multiplier" type="number" min="0.01" step="0.01" class="mono" /></label>
            <label>Futures symbol<input v-model="testnetForm.symbol" class="mono" placeholder="BTCUSDT" /></label>
            <label>Side<select v-model="testnetForm.side"><option value="BUY">BUY</option><option value="SELL">SELL</option></select></label>
            <label>Notional<input v-model.number="testnetForm.notional_usdt" type="number" min="100" step="1" class="mono" /></label>
            <label>Multiplier<input v-model.number="testnetForm.price_multiplier" type="number" min="0.95" max="1.05" step="0.001" class="mono" /></label>
          </div>
        </details>

        <details class="terminal-details danger-details">
          <summary>Live Controls</summary>
          <div class="action-grid compact-actions">
            <button :disabled="!selectedStrategyId || loading.live" @click="$emit('run-live')">{{ loading.live ? 'Creating...' : 'Live Batch' }}</button>
          </div>
        </details>
      </section>

      <section class="execution-grid">
        <article class="sub-panel">
          <header class="panel-header slim">
            <div>
              <p class="eyebrow">Execution Plans</p>
              <h3>Plans and Mode Readiness</h3>
            </div>
            <span class="chip">{{ executionPlans.length }} plans</span>
          </header>
          <div v-if="!executionPlans.length" class="empty-state">
            <strong>No execution plans</strong>
            <span>Create paper, spot demo, testnet, or live plans from the control panel.</span>
          </div>
          <div v-else class="ledger-list">
            <article v-for="plan in executionPlans.slice(0, 8)" :key="plan.plan_id" class="ledger-item">
              <div class="top-line">
              <strong class="truncate-id" :title="plan.strategy_id">{{ plan.strategy_id }}</strong>
                <span class="mode-chip">{{ plan.mode }}</span>
              </div>
              <small class="mono truncate-id" :title="plan.plan_id">{{ plan.plan_id }}</small>
              <div class="mini-grid">
                <span>orders {{ plan.orders?.length || 0 }}</span>
                <span>approved {{ plan.approved }}</span>
                <span>risk {{ plan.risk_checks?.pass ? 'pass' : 'block' }}</span>
              </div>
            </article>
          </div>
        </article>

        <article class="sub-panel">
          <header class="panel-header slim">
            <div>
              <p class="eyebrow">Execution Timeline</p>
              <h3>Orders and Positions</h3>
            </div>
            <span class="chip">{{ orders.length }} orders</span>
          </header>
          <OrderTimeline :orders="orders" :positions="positions" @cancel="$emit('cancel-order', $event)" />
        </article>
      </section>
    </div>

    <aside class="side-column">
      <section class="sub-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Strategy Registry</p>
            <h3>Available Strategies</h3>
          </div>
        </header>
        <div class="ledger-list">
          <article
            v-for="strategy in strategies"
            :key="strategy.strategy_id"
            class="ledger-item selectable"
            :class="{ active: selectedStrategyId === strategy.strategy_id }"
            @click="$emit('select-strategy', strategy.strategy_id)"
          >
            <strong class="two-line-clamp">{{ strategy.name }}</strong>
            <span>{{ strategy.version }}</span>
            <small>{{ strategy.signal_spec?.family || strategy.family || '-' }} / {{ strategy.signal_spec?.portfolio_mode || strategy.portfolio_mode || '-' }}</small>
          </article>
          <div v-if="!strategies.length" class="empty-state">
            <strong>No strategies</strong>
            <span>Register a strategy to enable execution planning.</span>
          </div>
        </div>
      </section>

      <section class="sub-panel">
        <header class="panel-header slim">
          <div>
            <p class="eyebrow">Approvals and Gates</p>
            <h3>Approval Queue</h3>
          </div>
        </header>
        <div class="ledger-list">
          <article v-for="approval in approvals" :key="approval.approval_id" class="ledger-item">
            <div class="top-line">
              <strong class="truncate-id" :title="approval.strategy_id">{{ approval.strategy_id }}</strong>
              <span :class="['mode-chip', tone(approval.status)]">{{ approval.mode || approval.status || '-' }}</span>
            </div>
            <small class="mono truncate-id" :title="approval.approval_id">{{ approval.approval_id }}</small>
            <span>Status {{ approval.status || '-' }}</span>
            <div class="approval-actions">
              <button v-if="approval.status === 'pending'" :disabled="loading.approve === approval.approval_id" @click="$emit('approve', approval.approval_id)">
                {{ loading.approve === approval.approval_id ? 'Approving...' : 'Approve' }}
              </button>
              <button v-if="approval.status === 'pending'" class="ghost" @click="$emit('reject', approval.approval_id)">Reject</button>
            </div>
          </article>
          <div v-if="!approvals.length" class="empty-state">
            <strong>No approvals pending</strong>
            <span>Approval batches appear after execution plans are created.</span>
          </div>
        </div>
      </section>

      <section class="sub-panel risk-column">
        <RiskPanel :events="riskEvents" :limit="6" @set-kill-switch="$emit('set-kill-switch', $event)" />
        <div class="kill-controls">
          <button class="ghost" @click="$emit('set-kill-switch', 'manual_hold')">Arm Hold</button>
          <button class="ghost" @click="$emit('set-kill-switch', 'inactive')">Return Inactive</button>
        </div>
      </section>
    </aside>
  </section>
</template>

<script setup>
import OrderTimeline from './OrderTimeline.vue';
import RiskPanel from './RiskPanel.vue';

defineProps({
  form: { type: Object, required: true },
  loading: { type: Object, required: true },
  selectedStrategyId: { type: String, default: '' },
  strategies: { type: Array, default: () => [] },
  approvals: { type: Array, default: () => [] },
  executionPlans: { type: Array, default: () => [] },
  orders: { type: Array, default: () => [] },
  positions: { type: Array, default: () => [] },
  riskEvents: { type: Array, default: () => [] },
  spotTestnetForm: { type: Object, required: true },
  testnetForm: { type: Object, required: true },
  tone: { type: Function, required: true },
});

defineEmits([
  'register-strategy',
  'run-backtest',
  'run-paper',
  'run-testnet',
  'run-spot-demo',
  'run-spot-testnet',
  'run-live',
  'set-kill-switch',
  'select-strategy',
  'approve',
  'reject',
  'cancel-order',
]);
</script>

<style scoped>
.execution-cockpit { display:grid; grid-template-columns:minmax(0,1fr) minmax(20rem,22rem); gap:.55rem; align-items:start; }

.main-column,.side-column,.control-panel,.execution-grid,.ledger-list,.risk-column{display:grid;gap:.55rem}

.control-panel,
.sub-panel {
  background: var(--clinical-surface-low);
  border-radius: var(--clinical-radius);
  padding: .68rem;
}

.panel-header,
.mode-ribbon,
.top-line,
.approval-actions,
.kill-controls {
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
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--clinical-text-muted);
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

.mode-chip,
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

.mode-chip.danger {
  color: var(--clinical-danger);
}

.action-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.42rem}
.compact-actions{grid-template-columns:repeat(2,minmax(0,1fr))}

.spot-testnet-form{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.42rem;margin-top:.48rem}

.form-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.42rem}

.form-grid.three {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

label {
  display: grid;
  gap: 0.22rem;
  color: var(--clinical-text-muted);
}

input,
select,
textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid transparent;
  border-radius: var(--clinical-radius-sm);
  padding: 0.48rem 0.58rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  font: inherit;
}

textarea {
  resize: vertical;
}

.execution-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.ledger-item,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.56rem;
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

.ledger-item.selectable {
  cursor: pointer;
}

.ledger-item.active {
  background: var(--clinical-surface-highest);
}

.mini-grid {
  display: flex;
  gap: 0.6rem;
  flex-wrap: wrap;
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
  padding: 0.46rem 0.68rem;
  min-height: 2rem;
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
  .execution-cockpit,
  .execution-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 900px) {
  .form-grid,
  .form-grid.three,
  .action-grid,
  .spot-testnet-form {
    grid-template-columns: 1fr;
  }
}
</style>
