<template>
  <section class="regime-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Regime Lab</p>
        <h3>Market State Slicing</h3>
      </div>
    </header>
    <div class="metric-strip">
      <span>Datasets {{ datasets.length }}</span>
      <span>Backtests {{ backtests.length }}</span>
      <span>Artifacts {{ artifacts.length }}</span>
    </div>
  </section>
</template>

<script setup>
defineProps({ datasets: { type: Array, default: () => [] }, backtests: { type: Array, default: () => [] }, artifacts: { type: Array, default: () => [] } });
</script>

<style scoped>
.regime-panel {
  display: grid;
  gap: 0.6rem;
}

.panel-head {
  display: flex;
  justify-content: space-between;
  gap: 0.6rem;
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

.metric-strip {
  display: flex;
  gap: 0.45rem;
  flex-wrap: wrap;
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
</style>
