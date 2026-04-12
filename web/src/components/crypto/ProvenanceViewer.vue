<template>
  <section class="provenance-viewer">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Provenance Viewer</p>
        <h3>Paper and Artifact Lineage</h3>
      </div>
      <span class="pill">{{ paperJobs.length }} jobs</span>
    </header>
    <article v-for="job in paperJobs.slice(0, 5)" :key="job.paper_job_id" class="provenance-item">
      <strong>{{ job.metadata?.report_source || job.report_url || job.report_file_path || job.paper_job_id }}</strong>
      <small>{{ job.target_type }} | {{ job.status }}</small>
      <span>{{ job.metadata?.source_type || 'paper-source' }}</span>
    </article>
    <div v-if="!paperJobs.length" class="empty-state">
      <strong>No paper provenance yet</strong>
      <span>Paper lineage will appear once jobs are created and provenance artifacts are registered.</span>
    </div>
  </section>
</template>

<script setup>
defineProps({ paperJobs: { type: Array, default: () => [] } });
</script>

<style scoped>
.provenance-viewer {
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

.pill {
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
  color: var(--clinical-text-muted);
}

.provenance-item,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.provenance-item small,
.provenance-item span,
.empty-state span {
  color: var(--clinical-text-muted);
}
</style>
