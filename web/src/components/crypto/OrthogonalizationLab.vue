<template>
  <section class="panel-card orth-lab">
    <header class="card-head">
      <div>
        <p class="eyebrow">Orthogonalization Lab</p>
        <h3>Correlation Matrix / Scree / Orthogonal Basis</h3>
      </div>
      <button :disabled="busy" @click="$emit('run')">{{ busy ? 'Running...' : 'Orthogonalize' }}</button>
    </header>

    <div v-if="payload.status === 'insufficient_data'" class="empty">{{ payload.reason || 'Need at least two usable factor vectors.' }}</div>

    <template v-else>
      <div class="two-col">
        <div class="matrix-card">
          <h4>Correlation Matrix</h4>
          <div class="matrix-scroll">
            <div class="matrix-grid" :style="{ gridTemplateColumns: `minmax(8.5rem,1.2fr) repeat(${labels.length}, minmax(5.2rem,1fr))` }">
              <span class="head" />
              <span v-for="label in labels" :key="`head-${label}`" class="head" :title="label">{{ shortLabel(label) }}</span>
              <template v-for="(row, rowIndex) in payload.correlation_matrix || []" :key="`row-${rowIndex}`">
                <span class="head row-label" :title="labels[rowIndex]">{{ shortLabel(labels[rowIndex] || `F${rowIndex + 1}`) }}</span>
                <span
                  v-for="(value, colIndex) in row"
                  :key="`cell-${rowIndex}-${colIndex}`"
                  class="cell"
                  :style="{ background: heatColor(value) }"
                >
                  {{ fmt(value) }}
                </span>
              </template>
            </div>
          </div>
        </div>
        <ScreePlot :points="payload.scree_points || []" />
      </div>

      <div class="summary-grid">
        <article v-for="(value, index) in payload.eigenvalues || []" :key="`eigen-${index}`" class="summary-card">
          <strong>PC{{ index + 1 }}</strong>
          <span>Eigen {{ fmt(value) }}</span>
          <span>Explained {{ percent((payload.explained_variance_ratio || [])[index]) }}</span>
        </article>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed } from 'vue';

import ScreePlot from './ScreePlot.vue';

const props = defineProps({
  payload: { type: Object, default: () => ({ status: 'insufficient_data', labels: [] }) },
  busy: { type: Boolean, default: false },
});

defineEmits(['run']);

const labels = computed(() => props.payload.labels || []);

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(3));
const percent = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : `${(Number(value) * 100).toFixed(1)}%`);
const shortLabel = (label) => {
  const value = String(label || '');
  if (value.length <= 18) return value;
  return `${value.slice(0, 8)}…${value.slice(-6)}`;
};
const heatColor = (value) => {
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return 'rgba(31,47,46,.06)';
  if (numeric >= 0.75) return 'rgba(46,164,79,.16)';
  if (numeric >= 0.35) return 'rgba(245,158,11,.16)';
  if (numeric <= -0.35) return 'rgba(239,68,68,.14)';
  return 'rgba(31,47,46,.08)';
};
</script>

<style scoped>
.orth-lab {
  display: grid;
  gap: 0.65rem;
}

.card-head {
  display: flex;
  justify-content: space-between;
  gap: 0.55rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0 0 0.12rem;
  color: var(--clinical-text-muted);
  font-size: 0.66rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

h3,
h4 {
  margin: 0;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.two-col {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 0.95fr);
  gap: 0.55rem;
  align-items: stretch;
}

.matrix-card,
.empty,
.summary-card {
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius-sm);
  padding: 0.65rem;
  background: var(--clinical-surface-lowest);
}

.matrix-card {
  display: grid;
  gap: 0.55rem;
  overflow: hidden;
}

.matrix-scroll {
  max-width: 100%;
  overflow: auto;
  padding-bottom: 0.15rem;
}

.matrix-grid {
  display: grid;
  gap: 0.22rem;
  min-width: max-content;
}

.head,
.cell {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--clinical-radius-sm);
  padding: 0.34rem 0.42rem;
  font-size: 0.74rem;
  line-height: 1.15;
  white-space: nowrap;
}

.head {
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
  font-weight: 800;
  letter-spacing: -0.02em;
}

.row-label {
  justify-content: flex-start;
}

.cell {
  color: var(--clinical-text);
  font-family: "JetBrains Mono", monospace;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(7rem, 1fr));
  gap: 0.45rem;
}

.summary-card {
  display: grid;
  gap: 0.14rem;
}

.summary-card span,
.empty {
  color: var(--clinical-text-muted);
}

button {
  border: 0;
  border-radius: var(--clinical-radius-sm);
  background: var(--clinical-primary);
  color: #fff;
  font-weight: 800;
  padding: 0.48rem 0.72rem;
}

@media (max-width: 900px) {
  .two-col {
    grid-template-columns: 1fr;
  }
}
</style>
