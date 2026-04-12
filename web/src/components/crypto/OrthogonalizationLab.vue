<template>
  <section class="panel-card">
    <header class="card-head">
      <div>
        <p class="eyebrow">Orthogonalization Lab</p>
        <h3>Orthogonalization Matrix Lab / 正交化矩阵实验室</h3>
      </div>
      <button :disabled="busy" @click="$emit('run')">{{ busy ? 'Running...' : 'Orthogonalize / 正交化' }}</button>
    </header>

    <div v-if="payload.status === 'insufficient_data'" class="empty">{{ payload.reason || 'Need at least two usable factor vectors.' }}</div>

    <template v-else>
      <div class="two-col">
        <div class="matrix-card">
          <h4>Correlation Matrix</h4>
          <div class="matrix-grid" :style="{ gridTemplateColumns: `minmax(7rem,1.2fr) repeat(${labels.length}, minmax(4.4rem,1fr))` }">
            <span class="head" />
            <span v-for="label in labels" :key="`head-${label}`" class="head">{{ label }}</span>
            <template v-for="(row, rowIndex) in payload.correlation_matrix || []" :key="`row-${rowIndex}`">
              <span class="head">{{ labels[rowIndex] || `F${rowIndex + 1}` }}</span>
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
const heatColor = (value) => {
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return 'rgba(31,47,46,.06)';
  if (numeric >= 0.75) return 'rgba(46,164,79,.16)';
  if (numeric >= 0.35) return 'rgba(255,183,3,.16)';
  if (numeric <= -0.35) return 'rgba(214,69,59,.16)';
  return 'rgba(31,47,46,.08)';
};
</script>

<style scoped>
.panel-card{display:grid;gap:.85rem}
.card-head{display:flex;justify-content:space-between;gap:.7rem;align-items:flex-start;flex-wrap:wrap}
.eyebrow{margin:0 0 .15rem;color:#8a5b08;font-size:.78rem;font-weight:800;text-transform:uppercase}
h3,h4{margin:0;color:#241f17}
.two-col{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem}
.matrix-card,.empty,.summary-card{border:1px solid rgba(42,30,11,.12);border-radius:1rem;padding:.9rem;background:#fffdfa}
.matrix-card{display:grid;gap:.7rem}
.matrix-grid{display:grid;gap:.35rem}
.head,.cell{display:flex;align-items:center;justify-content:center;border-radius:.8rem;padding:.45rem .35rem;font-size:.84rem}
.head{background:rgba(31,47,46,.08);color:#4f493d;font-weight:700}
.cell{color:#2c2418}
.summary-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.65rem}
.summary-card{display:grid;gap:.22rem}
.summary-card span,.empty{color:#6a6255}
button{border:0;border-radius:999px;background:linear-gradient(120deg,#ff7a18,#ffb703);color:#fff;font-weight:800;padding:.62rem .95rem}
@media (max-width:900px){.two-col{grid-template-columns:1fr}}
</style>
