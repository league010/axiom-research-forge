<template>
  <section class="decision-notebook">
    <header class="panel-head">
      <div>
        <p class="eyebrow">Decision Notebook</p>
        <h3>Context-Driven Memo / Review / Shortlist</h3>
      </div>
    </header>

    <div class="form-grid">
      <label>Owner Type<input :value="draft.owner_type" class="mono" readonly /></label>
      <label>Owner ID<input :value="draft.owner_id" class="mono" readonly /></label>
      <label>Title<input v-model="draft.title" /></label>
      <label>Review State<input v-model="draft.review_state" /></label>
    </div>

    <textarea v-model="draft.body_markdown" rows="7" placeholder="Write research conclusion, caveat, or production note..." />

    <div class="actions">
      <button @click="$emit('create-memo', memoPayload)">Save Memo</button>
      <button class="ghost" @click="$emit('create-review', reviewPayload)">Review</button>
      <button class="ghost" @click="$emit('shortlist', shortlistPayload)">Shortlist</button>
      <button class="ghost" @click="$emit('create-session', sessionPayload)">New Session</button>
    </div>

    <div class="memo-list">
      <article v-for="memo in memos.slice(0, 5)" :key="memo.memo_id" class="memo-card">
        <strong>{{ memo.title }}</strong>
        <small>{{ memo.owner_type }} {{ memo.owner_id }} | {{ memo.review_state || 'draft' }}</small>
      </article>
      <div v-if="!memos.length" class="empty-state">
        <strong>No memos yet</strong>
        <span>Use this notebook to persist conclusions, reviews, and shortlist decisions.</span>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, watch } from 'vue';

const props = defineProps({
  memos: { type: Array, default: () => [] },
  context: { type: Object, default: () => null },
  assistantSummary: { type: Object, default: () => ({}) },
});
defineEmits(['create-memo', 'create-review', 'shortlist', 'create-session']);

const draft = reactive({
  owner_type: 'analysis',
  owner_id: '',
  title: 'Research Memo',
  review_state: 'draft',
  body_markdown: '',
});

const composeBody = () => {
  const sections = [];
  if (props.assistantSummary?.conclusion) {
    sections.push(`Conclusion: ${props.assistantSummary.conclusion}`);
    if (props.assistantSummary?.conclusion_detail) sections.push(props.assistantSummary.conclusion_detail);
  }
  if (props.assistantSummary?.risk) {
    sections.push(`Risk: ${props.assistantSummary.risk}`);
    if (props.assistantSummary?.risk_detail) sections.push(props.assistantSummary.risk_detail);
  }
  if (props.assistantSummary?.suspicion) {
    sections.push(`Suspicion: ${props.assistantSummary.suspicion}`);
    if (props.assistantSummary?.suspicion_detail) sections.push(props.assistantSummary.suspicion_detail);
  }
  if (props.assistantSummary?.next_step) {
    sections.push(`Next: ${props.assistantSummary.next_step}`);
    if (props.assistantSummary?.next_step_detail) sections.push(props.assistantSummary.next_step_detail);
  }
  return sections.join('\n');
};

watch(
  () => [props.context, props.assistantSummary],
  () => {
    const context = props.context || {};
    draft.owner_type = context?.type || 'analysis';
    draft.owner_id = context?.id || '';
    draft.title = context?.label ? `${context.type || 'analysis'} / ${context.label} / review memo` : 'Research Memo';
    draft.body_markdown = composeBody();
  },
  { immediate: true, deep: true },
);

const memoPayload = computed(() => ({ ...draft, summary: draft.body_markdown.split('\n')[0] || '' }));
const reviewPayload = computed(() => ({
  target_type: draft.owner_type,
  target_id: draft.owner_id,
  review_state: draft.review_state || 'reviewed',
  comment: draft.body_markdown,
}));
const shortlistPayload = computed(() => ({
  target_type: draft.owner_type,
  target_id: draft.owner_id,
  reason: draft.title,
}));
const sessionPayload = computed(() => ({
  title: draft.title || 'Research Session',
  run_ids: draft.owner_type === 'research_run' && draft.owner_id ? [draft.owner_id] : [],
  model_ids: draft.owner_type === 'model_run' && draft.owner_id ? [draft.owner_id] : [],
  memo_ids: props.memos.map((memo) => memo.memo_id).filter(Boolean).slice(0, 5),
}));
</script>

<style scoped>
.decision-notebook,
.memo-list {
  display: grid;
  gap: 0.75rem;
}

.panel-head,
.actions {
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

input,
textarea,
button {
  border: 1px solid var(--clinical-ghost-border);
  border-radius: var(--clinical-radius-sm);
  padding: 0.7rem 0.85rem;
  background: var(--clinical-surface-lowest);
  color: var(--clinical-text);
}

textarea {
  resize: vertical;
}

.mono {
  font-family: "JetBrains Mono", monospace;
}

.memo-card,
.empty-state {
  display: grid;
  gap: 0.25rem;
  padding: 0.85rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.memo-card small,
.empty-state span {
  color: var(--clinical-text-muted);
}

button.ghost {
  background: var(--clinical-surface-container);
}

@media (max-width: 900px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
