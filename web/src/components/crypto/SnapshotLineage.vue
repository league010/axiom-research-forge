<template>
  <section class="lineage-panel">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Snapshot Lineage</p>
        <h3>Dataset Lineage</h3>
      </div>
    </header>
    <div class="metric-strip">
      <span>{{ nodes.length }} nodes</span>
      <span>{{ edges.length }} edges</span>
    </div>
    <article v-for="node in nodes.slice(0, limit)" :key="node.id" class="lineage-item">
      <strong>{{ node.label || node.id }}</strong>
      <small>{{ node.status || '-' }}</small>
      <div v-for="edge in outgoing(node.id)" :key="`${edge.source}-${edge.target}`" class="edge mono">-> {{ edge.target }}</div>
    </article>
    <div v-if="!nodes.length" class="empty-state">
      <strong>No lineage yet</strong>
      <span>Derived snapshots will appear as upstream/downstream edges.</span>
    </div>
  </section>
</template>

<script setup>
const props = defineProps({ lineage: { type: Object, default: () => ({ nodes: [], edges: [] }) }, limit: { type: Number, default: 8 } });
const nodes = props.lineage.nodes || [];
const edges = props.lineage.edges || [];
const outgoing = (id) => edges.filter((edge) => edge.source === id);
</script>

<style scoped>
.lineage-panel {
  display: grid;
  gap: 0.65rem;
}

.panel-head,
.metric-strip {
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

.lineage-item,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.8rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.lineage-item small,
.edge,
.empty-state span {
  color: var(--clinical-text-muted);
}

.mono {
  font-family: "JetBrains Mono", monospace;
}
</style>
