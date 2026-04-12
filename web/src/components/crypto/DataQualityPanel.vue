<template>
  <section class="quality-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Data Quality</p>
        <h3>Quality Reports</h3>
      </div>
      <span class="pill">{{ reports.length }} reports</span>
    </header>
    <div v-if="!reports.length" class="empty-state">
      <strong>No quality reports</strong>
      <span>Quality diagnostics appear after raw data has been cleaned and validated.</span>
    </div>
    <article v-for="report in reports.slice(0, limit)" :key="report.quality_id" class="quality-item">
      <div class="top-line">
        <strong>{{ report.data_type }}</strong>
        <span :class="['status', report.status]">{{ report.status || 'unknown' }}</span>
      </div>
      <p>cleaned {{ report.cleaned_rows }} / raw {{ report.raw_rows }}</p>
      <small>tier {{ report.maturity_tier }} | invalid {{ report.invalid_row_count }} | missing {{ report.missing_segment_count }}</small>
    </article>
  </section>
</template>

<script setup>
defineProps({ reports: { type: Array, default: () => [] }, limit: { type: Number, default: 8 } });
</script>

<style scoped>
.quality-panel {
  display: grid;
  gap: 0.7rem;
}

.panel-head,
.top-line {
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

h3,
p {
  margin: 0;
}

h3 {
  font-family: "Public Sans", sans-serif;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.quality-item,
.empty-state {
  display: grid;
  gap: 0.35rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.quality-item p,
.quality-item small,
.empty-state span {
  color: var(--clinical-text-muted);
}

.pill,
.status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.55rem;
  border-radius: var(--clinical-radius-sm);
  background: var(--clinical-surface-container);
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.validated { color: var(--clinical-success); }
.warning { color: var(--clinical-warning); }
</style>
