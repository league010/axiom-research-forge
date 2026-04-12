<template>
  <section class="split-planner">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Visual Split Planner</p>
        <h3>Train / Validation / Test</h3>
      </div>
    </header>
    <div class="bar">
      <span class="train" :style="{ width: widths.train + '%' }">Train</span>
      <span class="valid" :style="{ width: widths.valid + '%' }">Valid</span>
      <span class="test" :style="{ width: widths.test + '%' }">Test</span>
    </div>
    <div class="meta">
      <span>Embargo {{ embargoDays }}d</span>
      <span v-for="item in labels" :key="item">{{ item }}</span>
    </div>
    <div v-if="messages.length" class="messages">
      <span v-for="message in messages" :key="message">{{ message }}</span>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  trainRange: { type: Object, default: () => ({}) },
  validRange: { type: Object, default: () => ({}) },
  testRange: { type: Object, default: () => ({}) },
  embargoDays: { type: Number, default: 0 },
  messages: { type: Array, default: () => [] },
});

const parse = (value) => {
  const ts = Date.parse(value || '');
  return Number.isNaN(ts) ? null : ts;
};
const duration = (range) => Math.max(0, (parse(range.end) || 0) - (parse(range.start) || 0));
const widths = computed(() => {
  const train = duration(props.trainRange);
  const valid = duration(props.validRange);
  const test = duration(props.testRange);
  const total = Math.max(1, train + valid + test);
  return {
    train: Math.max(5, Math.round((train / total) * 100)),
    valid: Math.max(5, Math.round((valid / total) * 100)),
    test: Math.max(5, Math.round((test / total) * 100)),
  };
});
const labels = computed(() => [
  `Train ${props.trainRange.start || '-'} -> ${props.trainRange.end || '-'}`,
  `Valid ${props.validRange.start || '-'} -> ${props.validRange.end || '-'}`,
  `Test ${props.testRange.start || '-'} -> ${props.testRange.end || '-'}`,
]);
</script>

<style scoped>
.split-planner {
  display: grid;
  gap: 0.75rem;
}

.panel-head,
.meta,
.messages {
  display: flex;
  gap: 0.45rem;
  flex-wrap: wrap;
  justify-content: space-between;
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

.bar {
  height: 2rem;
  border-radius: var(--clinical-radius-sm);
  overflow: hidden;
  display: flex;
  background: var(--clinical-surface-container);
}

.bar span {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-weight: 800;
  font-size: 0.72rem;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.train { background: var(--clinical-primary); }
.valid { background: var(--clinical-warning); }
.test { background: #d95d39; }

.meta span,
.messages span {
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

.messages span {
  background: rgba(239, 68, 68, 0.08);
  color: var(--clinical-danger);
}
</style>
