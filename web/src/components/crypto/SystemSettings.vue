<template>
  <section class="settings">
    <div class="settings-head">
      <div>
        <p class="eyebrow">Clinical Ledger</p>
        <h2>System Settings</h2>
        <p>
          Configure model routing, exchange connectivity, infrastructure, and safety
          controls. Secrets remain masked in the browser and are only persisted to the
          backend `.env`.
        </p>
      </div>
      <div class="actions">
        <button :disabled="loading" @click="loadAll">Load Config</button>
        <button :disabled="loading" @click="saveConfig">Save Config</button>
        <button class="ghost" :disabled="loading" @click="validateOnly">Validate Only</button>
      </div>
    </div>

    <div class="stats-grid">
      <article class="stat-card">
        <span>Active chat</span>
        <strong class="mono">{{ config.values?.CHAT_MODEL?.value || '-' }}</strong>
      </article>
      <article class="stat-card">
        <span>Embedding</span>
        <strong class="mono">{{ config.values?.EMBEDDING_MODEL?.value || '-' }}</strong>
      </article>
      <article class="stat-card">
        <span>Chat authority</span>
        <strong class="mono">{{ config.values?.OPENAI_API_BASE?.value || '-' }}</strong>
      </article>
      <article class="stat-card">
        <span>Reserved routes</span>
        <strong class="mono">{{ reservedFilledCount }}/{{ routingRows.length }}</strong>
      </article>
    </div>

    <nav class="subtabs">
      <button
        v-for="group in groups"
        :key="group.group"
        :class="{ active: activeGroup === group.group }"
        @click="activeGroup = group.group"
      >
        {{ labels[group.group] || group.group }}
      </button>
      <button :class="{ active: activeGroup === 'verification' }" @click="activeGroup = 'verification'">
        Verification
      </button>
    </nav>

    <RoutingMatrixEditor
      v-if="activeGroup === 'llm'"
      :rows="routingRows"
      :draft="draft"
      :values="config.values || {}"
      :api-authority="draft.OPENAI_API_BASE || config.values?.OPENAI_API_BASE?.value || 'inherits current chat authority'"
    />

    <ConfigFormSection
      v-if="currentGroup"
      :title="labels[currentGroup.group] || currentGroup.group"
      :description="descriptions[currentGroup.group] || ''"
      :fields="currentGroup.fields"
      :values="config.values || {}"
      :draft="draft"
    />

    <section v-if="activeGroup === 'verification'" class="verify-panel">
      <div class="verify-options">
        <label><input v-model="verifyOptions.run_frontend_build" type="checkbox" /> Run frontend build</label>
        <label><input v-model="verifyOptions.binance_public_probe" type="checkbox" /> Probe Binance public API</label>
        <label><input v-model="verifyOptions.binance_spot_demo_probe" type="checkbox" /> Probe Binance Spot Demo</label>
        <label><input v-model="verifyOptions.binance_spot_testnet_probe" type="checkbox" /> Probe Binance Spot Test Network</label>
        <label><input v-model="verifyOptions.live_llm_probe" type="checkbox" /> Run live chat probe</label>
        <label><input v-model="verifyOptions.live_embedding_probe" type="checkbox" /> Run live embedding probe</label>
        <label><input v-model="verifyOptions.binance_testnet_probe" type="checkbox" /> Probe Binance futures demo</label>
      </div>
      <div class="actions">
        <button :disabled="loading" @click="runVerification">Run Full Verification</button>
      </div>
      <div class="status-grid">
        <EnvironmentStatusCard
          v-for="step in verification.steps || []"
          :key="step.name"
          :title="step.name"
          :status="step.status"
          :detail="step.error || step.reason || step.issue || step.suggestion || ''"
        />
      </div>
      <VerificationTimeline :steps="verification.steps || []" />
    </section>

    <div v-if="message" :class="['message', messageType]">{{ message }}</div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';

import ConfigFormSection from './ConfigFormSection.vue';
import EnvironmentStatusCard from './EnvironmentStatusCard.vue';
import RoutingMatrixEditor from './RoutingMatrixEditor.vue';
import VerificationTimeline from './VerificationTimeline.vue';
import {
  loadCryptoConfig,
  loadCryptoConfigSchema,
  loadCryptoEnvironmentStatus,
  saveCryptoConfig,
  validateCryptoConfig,
  verifyCryptoEnvironment,
} from '../../utils/cryptoConfigApi';

const groups = ref([]);
const config = ref({ values: {} });
const draft = reactive({});
const verification = ref({ steps: [] });
const activeGroup = ref('llm');
const loading = ref(false);
const message = ref('');
const messageType = ref('info');
const verifyOptions = reactive({
  run_frontend_build: false,
  binance_public_probe: false,
  binance_spot_demo_probe: false,
  binance_spot_testnet_probe: false,
  live_llm_probe: false,
  live_embedding_probe: false,
  binance_testnet_probe: false,
});

const labels = {
  llm: 'LLM Config',
  exchange: 'Exchange Config',
  infra: 'Infrastructure',
  safety: 'Safety Gates',
};

const descriptions = {
  llm: 'Configure active chat and embedding settings, plus reserve future per-module model routes.',
  exchange: 'Configure Binance public, futures demo/testnet, Spot Demo, Spot Test Network, and live authorities.',
  infra: 'Configure metadata backend, Redis, workspace paths, and API host binding.',
  safety: 'Configure offline-safe defaults, budget constraints, and live execution gates.',
};

const routingRows = [
  { key: 'DEFAULT_CHAT_MODEL', label: 'Default chat', description: 'Reserved default route for general chat tasks.' },
  { key: 'RESEARCH_FACTOR_MODEL', label: 'Factor research', description: 'Reserved route for factor research and loop generation.' },
  { key: 'MODEL_LAB_MODEL', label: 'Model lab', description: 'Reserved route for model-lab specific generation and diagnostics.' },
  { key: 'PAPER_EXTRACTION_MODEL', label: 'Paper extraction', description: 'Reserved route for paper parsing and proposal extraction.' },
  { key: 'IDEA_STUDIO_MODEL', label: 'Idea studio', description: 'Reserved route for idea-to-candidate generation.' },
  { key: 'ANALYSIS_REVIEW_MODEL', label: 'Analysis review', description: 'Reserved route for memos, review, and comparison assistance.' },
  { key: 'FALLBACK_CHAT_MODEL', label: 'Fallback', description: 'Reserved fallback route when the active chat model is unavailable.' },
];

const currentGroup = computed(() => groups.value.find((group) => group.group === activeGroup.value));
const reservedFilledCount = computed(() => routingRows.filter((row) => draft[row.key] || config.value.values?.[row.key]?.value).length);

const setMessage = (text, type = 'info') => {
  message.value = text;
  messageType.value = type;
};

const hydrateDraft = () => {
  Object.keys(draft).forEach((key) => delete draft[key]);
  for (const group of groups.value) {
    for (const field of group.fields) {
      draft[field.key] = field.secret ? '' : (config.value.values?.[field.key]?.value || field.default || '');
    }
  }
};

const loadAll = async () => {
  loading.value = true;
  try {
    const [schema, cfg, status] = await Promise.all([
      loadCryptoConfigSchema(),
      loadCryptoConfig(),
      loadCryptoEnvironmentStatus(),
    ]);
    groups.value = schema.groups || [];
    config.value = cfg || { values: {} };
    verification.value = status || { steps: [] };
    hydrateDraft();
    setMessage('Config loaded. Secrets remain redacted.', 'success');
  } catch (error) {
    setMessage(error?.message || String(error), 'danger');
  } finally {
    loading.value = false;
  }
};

const saveConfig = async () => {
  loading.value = true;
  try {
    await saveCryptoConfig(draft);
    setMessage('Config saved to .env. Restart backend for env-only settings to take effect.', 'success');
    await loadAll();
  } catch (error) {
    setMessage(error?.response?.data?.error || error?.message || String(error), 'danger');
  } finally {
    loading.value = false;
  }
};

const validateOnly = async () => {
  const result = await validateCryptoConfig(draft);
  setMessage(result.valid ? 'Config is valid.' : (result.errors || []).join(' | '), result.valid ? 'success' : 'danger');
};

const runVerification = async () => {
  if ((verifyOptions.live_llm_probe || verifyOptions.live_embedding_probe || verifyOptions.binance_spot_demo_probe || verifyOptions.binance_spot_testnet_probe || verifyOptions.binance_testnet_probe)
    && !window.confirm('This may access external services or consume quota. Continue?')) {
    return;
  }
  loading.value = true;
  try {
    verification.value = await verifyCryptoEnvironment(verifyOptions);
    setMessage(`Verification finished: ${verification.value.status}`, verification.value.status === 'ok' ? 'success' : 'warn');
  } catch (error) {
    setMessage(error?.message || String(error), 'danger');
  } finally {
    loading.value = false;
  }
};

onMounted(loadAll);
</script>

<style scoped>
.settings {
  display: grid;
  gap: 1rem;
}

.eyebrow {
  margin: 0 0 0.2rem;
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--clinical-text-muted);
}

.settings-head,
.actions,
.subtabs,
.verify-options {
  display: flex;
  gap: 0.6rem;
  align-items: flex-start;
  flex-wrap: wrap;
  justify-content: space-between;
}

.settings-head h2 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.settings-head p {
  margin: 0.3rem 0 0;
  color: var(--clinical-text-muted);
  max-width: 72rem;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.75rem;
}

.stat-card {
  display: grid;
  gap: 0.3rem;
  padding: 0.9rem;
  background: var(--clinical-surface-lowest);
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius);
}

.stat-card span {
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--clinical-text-muted);
}

.stat-card strong {
  color: var(--clinical-primary);
  font-size: 1rem;
}

.mono {
  font-family: "JetBrains Mono", monospace;
}

.subtabs {
  justify-content: flex-start;
}

.subtabs button {
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text-muted);
  border: 1px solid var(--clinical-ghost-border);
  box-shadow: none;
}

.subtabs button.active {
  background: rgba(15, 76, 92, 0.1);
  color: var(--clinical-primary);
  border-color: rgba(0, 52, 65, 0.18);
}

button {
  border: 0;
  cursor: pointer;
  border-radius: var(--clinical-radius-sm);
  background: linear-gradient(180deg, var(--clinical-primary), var(--clinical-primary-soft));
  color: #fff;
  font-family: "Public Sans", sans-serif;
  font-weight: 800;
  padding: 0.72rem 1rem;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

button.ghost {
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
  border: 1px solid var(--clinical-ghost-border);
}

button:disabled {
  opacity: 0.5;
}

.verify-panel {
  display: grid;
  gap: 1rem;
  padding: 1rem;
  background: var(--clinical-surface-lowest);
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius);
}

.verify-options {
  justify-content: flex-start;
}

.verify-options label {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  color: var(--clinical-text-muted);
}

.status-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));
  gap: 0.75rem;
}

.message {
  border-radius: var(--clinical-radius);
  padding: 0.75rem;
  background: var(--clinical-surface-container);
}

.success { color: var(--clinical-success); }
.warn { color: var(--clinical-warning); }
.danger { color: var(--clinical-danger); }

@media (max-width: 900px) {
  .stats-grid {
    grid-template-columns: 1fr;
  }
}
</style>
