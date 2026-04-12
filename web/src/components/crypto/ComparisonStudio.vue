<template>
  <section class="comparison-studio">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Comparison Studio</p>
        <h3>Run / Model / Strategy Compare</h3>
      </div>
      <button @click="$emit('create-comparison', payload)">Create Comparison</button>
    </header>

    <div class="form-grid">
      <label>Type<input v-model="draft.comparison_type" placeholder="run" class="mono" /></label>
      <label>Member IDs<input v-model="memberIds" placeholder="id1,id2,id3" class="mono" /></label>
    </div>

    <div v-if="comparisons.length" class="ledger-list">
      <article v-for="item in comparisons.slice(0, 5)" :key="item.comparison_id" class="ledger-item">
        <strong>{{ item.comparison_type }}</strong>
        <small>{{ item.metrics?.member_count || item.members?.length || 0 }} members</small>
      </article>
    </div>
    <div v-else class="empty-state">
      <strong>No comparisons yet</strong>
      <span>Create a comparison from run/model/strategy identifiers.</span>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from 'vue';

defineProps({ comparisons: { type: Array, default: () => [] } });
defineEmits(['create-comparison']);

const memberIds = ref('');
const draft = reactive({ comparison_type: 'run' });
const payload = computed(() => ({
  comparison_type: draft.comparison_type,
  members: memberIds.value
    .split(',')
    .map((id) => id.trim())
    .filter(Boolean)
    .map((id) => ({ id })),
}));
</script>

<style scoped>
.comparison-studio,
.ledger-list {
  display: grid;
  gap: 0.75rem;
}

.panel-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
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

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.7rem;
}

label {
  display: grid;
  gap: 0.35rem;
  color: var(--clinical-text-muted);
}

input {
  border: 1px solid transparent;
  border-radius: var(--clinical-radius-sm);
  padding: 0.7rem 0.85rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
}

.ledger-item,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.ledger-item small,
.empty-state span {
  color: var(--clinical-text-muted);
}

.mono {
  font-family: "JetBrains Mono", monospace;
}

button {
  width: max-content;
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

@media (max-width: 900px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
