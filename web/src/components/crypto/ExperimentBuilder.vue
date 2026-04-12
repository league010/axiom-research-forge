<template>
  <section class="experiment-builder">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Experiment Builder</p>
        <h3>Research Setup Bench</h3>
      </div>
      <button @click="$emit('create-research-run')">Create Research Run</button>
    </header>
    <div class="metric-strip">
      <span>Dataset {{ datasetId || '-' }}</span>
      <span>Loop {{ loopN }}</span>
      <span>Budget {{ budgetMode }}</span>
      <span>Max LLM {{ maxLlmCalls }}</span>
    </div>
    <VisualSplitPlanner
      :train-range="trainRange"
      :valid-range="validRange"
      :test-range="testRange"
      :embargo-days="embargoDays"
      :messages="messages"
    />
  </section>
</template>

<script setup>
import VisualSplitPlanner from './VisualSplitPlanner.vue';

defineProps({
  datasetId: { type: String, default: '' },
  loopN: { type: Number, default: 0 },
  budgetMode: { type: String, default: 'low' },
  maxLlmCalls: { type: Number, default: 0 },
  trainRange: { type: Object, default: () => ({}) },
  validRange: { type: Object, default: () => ({}) },
  testRange: { type: Object, default: () => ({}) },
  embargoDays: { type: Number, default: 0 },
  messages: { type: Array, default: () => [] },
});
defineEmits(['create-research-run']);
</script>

<style scoped>
.experiment-builder {
  display: grid;
  gap: 0.85rem;
}

.panel-head,
.metric-strip {
  display: flex;
  justify-content: space-between;
  gap: 0.7rem;
  flex-wrap: wrap;
  align-items: flex-start;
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

.metric-strip span {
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

button {
  border: 0;
  border-radius: var(--clinical-radius-sm);
  background: linear-gradient(180deg, var(--clinical-primary), var(--clinical-primary-soft));
  color: #fff;
  font-family: "Public Sans", sans-serif;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  padding: 0.62rem 0.95rem;
}
</style>
