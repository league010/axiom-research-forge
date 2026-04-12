<template>
  <div class="significance">
    <div class="metric"><span>Mean</span><strong class="mono">{{ fmt(ci.mean) }}</strong></div>
    <div class="metric"><span>CI</span><strong class="mono">{{ fmt(ci.lower) }} / {{ fmt(ci.upper) }}</strong></div>
    <div class="metric"><span>t-stat</span><strong class="mono">{{ fmt(ttest.t_stat) }}</strong></div>
    <div class="metric"><span>p-value</span><strong class="mono">{{ fmt(ttest.p_value) }}</strong></div>
    <div class="metric"><span>Significant</span><strong>{{ ttest.significant ? 'yes' : 'no' }}</strong></div>
  </div>
</template>

<script setup>
defineProps({ ci: { type: Object, default: () => ({}) }, ttest: { type: Object, default: () => ({}) } });
const fmt = (v) => (v === null || v === undefined || Number.isNaN(Number(v)) ? '-' : Number(v).toFixed(5));
</script>

<style scoped>
.significance {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0.6rem;
}

.metric {
  display: grid;
  gap: 0.2rem;
  padding: 0.7rem 0.8rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.metric span {
  color: var(--clinical-text-muted);
  font-size: 0.74rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.mono {
  font-family: "JetBrains Mono", monospace;
}

@media (max-width: 900px) {
  .significance {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
