<template>
  <section class="comparison-studio">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Comparison Studio</p>
        <h3>Baseline / Candidate Compare</h3>
      </div>
      <button :disabled="!canCreate" @click="queueComparison">Create Comparison</button>
    </header>

    <div class="form-grid">
      <label>
        Comparison Type
        <select v-model="draft.comparison_type">
          <option v-for="type in typeOptions" :key="type" :value="type">{{ type }}</option>
        </select>
      </label>
      <label>
        Baseline
        <select v-model="baselineId">
          <option value="">Select baseline</option>
          <option v-for="item in filteredCandidates" :key="item.id" :value="item.id">{{ item.label }}</option>
        </select>
      </label>
      <label>
        Candidate
        <select v-model="candidateId">
          <option value="">Select candidate</option>
          <option v-for="item in candidateOptions" :key="item.id" :value="item.id">{{ item.label }}</option>
        </select>
      </label>
    </div>

    <div class="recommended-row">
      <span class="chip">baseline {{ baselineLabel || 'unset' }}</span>
      <span class="chip">candidate {{ candidateLabel || 'unset' }}</span>
      <span class="chip">{{ canCreate ? 'ready' : 'waiting for pair' }}</span>
    </div>

    <div v-if="comparisons.length" class="ledger-list">
      <article
        v-for="(item, index) in comparisons.slice(0, 5)"
        :key="item.comparison_id"
        class="ledger-item"
        :class="{ highlighted: isHighlighted(item, index) }"
      >
        <div class="row-head">
          <strong>{{ item.comparison_type }}</strong>
          <span class="chip">{{ item.metrics?.aligned_metric_count || item.aligned_metrics?.length || 0 }} aligned</span>
        </div>
        <small>{{ item.metrics?.member_count || item.members?.length || 0 }} members</small>
        <p v-if="winnerSummary(item)">{{ winnerSummary(item) }}</p>
        <p v-if="differenceSummary(item)">{{ differenceSummary(item) }}</p>
      </article>
    </div>
    <div v-else class="empty-state">
      <strong>No comparisons yet</strong>
      <span>Create a baseline-vs-candidate comparison from real objects.</span>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';

const props = defineProps({
  comparisons: { type: Array, default: () => [] },
  candidates: { type: Array, default: () => [] },
  currentContext: { type: Object, default: () => null },
  currentPayload: { type: Object, default: () => ({}) },
});
const emit = defineEmits(['create-comparison']);

const baselineId = ref('');
const candidateId = ref('');
const lastRequested = ref(null);
const draft = reactive({ comparison_type: 'backtest' });

const typeOptions = computed(() => [...new Set(props.candidates.map((item) => item.type).filter(Boolean))]);
const filteredCandidates = computed(() => props.candidates.filter((item) => item.type === draft.comparison_type));
const candidateOptions = computed(() => filteredCandidates.value.filter((item) => item.id !== baselineId.value));
const baselineLabel = computed(() => filteredCandidates.value.find((item) => item.id === baselineId.value)?.label || '');
const candidateLabel = computed(() => candidateOptions.value.find((item) => item.id === candidateId.value)?.label || '');
const canCreate = computed(() => Boolean(baselineId.value && candidateId.value && baselineId.value !== candidateId.value));

const recommendCandidate = () => {
  const baseline = filteredCandidates.value.find((item) => item.id === baselineId.value);
  if (!baseline) return '';
  const sameDataset = candidateOptions.value.find((item) => item.dataset_id && item.dataset_id === baseline.dataset_id);
  if (sameDataset) return sameDataset.id;
  const samePrefix = candidateOptions.value.find((item) => (item.label || '').split('·')[0] === (baseline.label || '').split('·')[0]);
  if (samePrefix) return samePrefix.id;
  return candidateOptions.value[0]?.id || '';
};

const syncDraftToContext = () => {
  const context = props.currentContext;
  if (!context?.id || !context?.type) return;
  draft.comparison_type = context.type;
  baselineId.value = context.id;
  candidateId.value = recommendCandidate();
};

watch(
  () => [props.currentContext, props.candidates],
  () => {
    syncDraftToContext();
  },
  { immediate: true, deep: true },
);

watch(
  () => draft.comparison_type,
  () => {
    if (!filteredCandidates.value.some((item) => item.id === baselineId.value)) {
      baselineId.value = filteredCandidates.value.find((item) => item.id === props.currentContext?.id)?.id || filteredCandidates.value[0]?.id || '';
    }
    if (!candidateOptions.value.some((item) => item.id === candidateId.value)) {
      candidateId.value = recommendCandidate();
    }
  },
);

watch(baselineId, () => {
  if (!candidateOptions.value.some((item) => item.id === candidateId.value)) {
    candidateId.value = recommendCandidate();
  }
});

const payload = computed(() => ({
  comparison_type: draft.comparison_type,
  baseline_id: baselineId.value || null,
  members: [baselineId.value, candidateId.value]
    .filter(Boolean)
    .map((id) => {
      const item = props.candidates.find((candidate) => candidate.id === id);
      return { id, type: item?.type || draft.comparison_type, label: item?.label };
    }),
}));

const queueComparison = () => {
  if (!canCreate.value) return;
  lastRequested.value = { baselineId: baselineId.value, candidateId: candidateId.value, comparison_type: draft.comparison_type };
  emit('create-comparison', payload.value);
};

const winnerSummary = (item) => {
  const winner = item?.winner_by_metric || {};
  const firstKey = Object.keys(winner)[0];
  if (!firstKey) return '';
  const row = winner[firstKey];
  return `${firstKey}: ${row.member_id} wins`;
};

const differenceSummary = (item) => {
  const firstDifference = (item?.differences || [])[0];
  if (!firstDifference) return '';
  return `${firstDifference.metric} spread ${firstDifference.spread}`;
};

const isHighlighted = (item, index) => {
  if (!lastRequested.value) return index === 0;
  const ids = new Set((item?.members || []).map((member) => member.id));
  return (
    item?.comparison_type === lastRequested.value.comparison_type
    && ids.has(lastRequested.value.baselineId)
    && ids.has(lastRequested.value.candidateId)
  );
};
</script>

<style scoped>
.comparison-studio,
.ledger-list {
  display: grid;
  gap: 0.75rem;
}

.panel-head,
.row-head,
.recommended-row {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--clinical-text-muted);
}

h3 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.7rem;
}

label {
  display: grid;
  gap: 0.35rem;
  color: var(--clinical-text-muted);
}

select,
button {
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius-sm);
  padding: 0.7rem 0.85rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
}

button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.55rem;
  background: var(--clinical-surface-container);
  border-radius: var(--clinical-radius-sm);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--clinical-text-muted);
}

.ledger-item,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.ledger-item.highlighted {
  background: color-mix(in srgb, var(--clinical-primary) 8%, var(--clinical-surface-lowest));
}

.ledger-item small,
.ledger-item p,
.empty-state span {
  margin: 0;
  color: var(--clinical-text-muted);
}

@media (max-width: 900px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
