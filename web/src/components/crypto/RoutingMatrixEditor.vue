<template>
  <section class="routing-matrix">
    <header class="routing-head">
      <div>
        <p class="routing-eyebrow">Model Routing Matrix</p>
        <h3>Reserved Model Slots</h3>
      </div>
      <span class="routing-badge">schema-driven</span>
    </header>
    <div class="routing-table-wrap">
      <table class="routing-table">
        <thead>
          <tr>
            <th>Module Entry</th>
            <th>Model Slot</th>
            <th>Current Value</th>
            <th>API Authority</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.key">
            <td>
              <strong>{{ row.label }}</strong>
              <small>{{ row.description }}</small>
            </td>
            <td>
              <input
                v-model="draft[row.key]"
                :placeholder="row.placeholder || 'Reserved model id'"
                class="mono-input"
              />
            </td>
            <td>
              <span class="mono-inline">{{ values[row.key]?.value || draft[row.key] || 'inherits active chat model' }}</span>
            </td>
            <td>
              <span class="mono-inline">{{ apiAuthority }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="routing-footer">
      <p>
        These slots are reserved for future per-module routing. Current runtime still uses the active
        `CHAT_MODEL` unless dedicated routing logic is added later.
      </p>
    </div>
  </section>
</template>

<script setup>
defineProps({
  rows: { type: Array, default: () => [] },
  draft: { type: Object, required: true },
  values: { type: Object, default: () => ({}) },
  apiAuthority: { type: String, default: '' },
});
</script>

<style scoped>
.routing-matrix {
  display: grid;
  gap: 0.9rem;
  background: var(--clinical-surface-lowest);
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius);
  padding: 1rem;
}

.routing-head,
.routing-footer {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.routing-eyebrow {
  margin: 0 0 0.15rem;
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--clinical-text-muted);
}

h3 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  color: var(--clinical-primary);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.routing-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.22rem 0.55rem;
  border-radius: var(--clinical-radius-sm);
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.routing-table-wrap {
  overflow-x: auto;
}

.routing-table {
  width: 100%;
  border-collapse: collapse;
  min-width: 52rem;
}

.routing-table th {
  text-align: left;
  padding: 0.7rem 0.75rem;
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--clinical-text-muted);
  background: var(--clinical-surface-low);
}

.routing-table td {
  padding: 0.8rem 0.75rem;
  vertical-align: top;
  border-top: 1px solid var(--clinical-ghost-border);
}

.routing-table td strong {
  display: block;
  color: var(--clinical-text);
}

.routing-table td small,
.routing-footer p {
  color: var(--clinical-text-muted);
  line-height: 1.5;
}

.mono-input,
.mono-inline {
  font-family: "JetBrains Mono", monospace;
  font-size: 0.8rem;
}

.mono-inline {
  word-break: break-all;
  color: var(--clinical-primary);
}
</style>
