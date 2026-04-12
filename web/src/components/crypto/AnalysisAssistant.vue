<template>
  <section class="assistant-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Analysis Assistant</p>
        <h3>Conclusion / Risk / Suspicion / Next</h3>
      </div>
      <div class="head-chips">
        <span class="chip">{{ context?.type || 'no-context' }}</span>
        <span class="chip" :class="confidenceClass">{{ confidence }}</span>
      </div>
    </header>

    <div class="assistant-grid">
      <article class="assistant-card">
        <strong>Conclusion</strong>
        <p>{{ conclusion || 'No conclusion yet. Select a context with real diagnostics.' }}</p>
        <small v-if="conclusionDetail">{{ conclusionDetail }}</small>
      </article>

      <article class="assistant-card warning">
        <strong>Risk</strong>
        <p>{{ risk || 'No explicit risk warning from the current payload.' }}</p>
        <small v-if="riskDetail">{{ riskDetail }}</small>
      </article>

      <article class="assistant-card suspicion">
        <strong>Suspicion</strong>
        <p>{{ suspicion || 'No suspicious pattern is currently highlighted.' }}</p>
        <small v-if="suspicionDetail">{{ suspicionDetail }}</small>
      </article>

      <article class="assistant-card next">
        <strong>Next Step</strong>
        <p>{{ nextStep || 'No suggested next step is available.' }}</p>
        <small v-if="nextStepDetail">{{ nextStepDetail }}</small>
      </article>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  context: { type: Object, default: () => ({}) },
  payload: { type: Object, default: () => ({}) },
  activeTab: { type: String, default: 'factor' },
});

const fallbackFromCards = (tone) => {
  const cards = Array.isArray(props.payload?.summary_cards) ? props.payload.summary_cards : [];
  return cards.find((item) => item?.tone === tone);
};

const assistant = computed(() => props.payload?.assistant_summary || {});
const conclusion = computed(() => assistant.value?.conclusion || (props.payload?.insights || [])[0] || '');
const conclusionDetail = computed(() => assistant.value?.conclusion_detail || fallbackFromCards('success')?.why || '');
const risk = computed(() => assistant.value?.risk || (props.payload?.warnings || [])[0] || '');
const riskDetail = computed(() => assistant.value?.risk_detail || fallbackFromCards('danger')?.why || '');
const suspicion = computed(() => assistant.value?.suspicion || fallbackFromCards('warn')?.label || '');
const suspicionDetail = computed(() => assistant.value?.suspicion_detail || fallbackFromCards('warn')?.why || '');
const nextStep = computed(() => assistant.value?.next_step || (props.payload?.next_actions || [])[0] || '');
const nextStepDetail = computed(() => assistant.value?.next_step_detail || '');
const confidence = computed(() => assistant.value?.confidence || 'weak');
const confidenceClass = computed(() => {
  if (confidence.value === 'strong') return 'success';
  if (confidence.value === 'mixed') return 'warn';
  return 'danger';
});
</script>

<style scoped>
.assistant-panel,
.assistant-grid {
  display: grid;
  gap: 0.85rem;
}

.panel-head,
.head-chips {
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

.chip.success {
  color: var(--clinical-success);
}

.chip.warn {
  color: var(--clinical-warning);
}

.chip.danger {
  color: var(--clinical-danger);
}

.assistant-card {
  display: grid;
  gap: 0.35rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.assistant-card.warning {
  background: color-mix(in srgb, var(--clinical-warning) 10%, var(--clinical-surface-lowest));
}

.assistant-card.suspicion {
  background: color-mix(in srgb, var(--clinical-danger) 8%, var(--clinical-surface-lowest));
}

.assistant-card.next {
  background: color-mix(in srgb, var(--clinical-success) 8%, var(--clinical-surface-lowest));
}

.assistant-card strong {
  color: var(--clinical-text);
}

.assistant-card p,
.assistant-card small {
  margin: 0;
  color: var(--clinical-text-muted);
  font-size: 0.9rem;
}
</style>
