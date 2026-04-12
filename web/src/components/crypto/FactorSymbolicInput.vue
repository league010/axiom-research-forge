<template>
  <section class="symbolic-editor">
    <header class="editor-head">
      <div>
        <p class="eyebrow">Symbolic Input</p>
        <h3>Factor Symbolic Editor</h3>
      </div>
      <div class="editor-actions">
        <span class="window-dot danger"></span>
        <span class="window-dot warn"></span>
        <span class="window-dot success"></span>
        <button :disabled="busy" @click="submitProposal">{{ busy ? 'Saving...' : 'Save Proposal' }}</button>
      </div>
    </header>

    <div class="editor-grid">
      <label class="idea-zone">
        <span>Natural language intent</span>
        <textarea
          v-model="draft.idea_text"
          rows="4"
          placeholder="Identify funding carry with short-term momentum confirmation and turnover control."
        />
      </label>
      <label class="formula-zone">
        <span>Symbolic formula</span>
        <textarea
          v-model="draft.symbolic_text"
          rows="7"
          placeholder="zscore(funding_rate) * rank(ret_4 / vol_16)"
          class="mono"
        />
      </label>
    </div>

    <div class="meta-grid">
      <label>Title<input v-model="draft.title" placeholder="carry_momentum_v1" class="mono" /></label>
      <label>Source<select v-model="draft.source"><option value="manual">manual</option><option value="paper">paper</option><option value="idea_studio">idea_studio</option></select></label>
      <label>Review state<select v-model="draft.review_state"><option value="draft">draft</option><option value="review">review</option><option value="shortlist">shortlist</option><option value="reject">reject</option></select></label>
      <label>Quality score<input v-model.number="draft.quality_score" type="number" min="0" max="1" step="0.01" class="mono" /></label>
    </div>

    <div class="normalized-strip">
      <span class="eyebrow">Normalized expression</span>
      <strong class="mono">{{ normalizedExpression }}</strong>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive } from 'vue';

defineProps({
  busy: { type: Boolean, default: false },
});

const emit = defineEmits(['submit']);

const draft = reactive({
  title: '',
  idea_text: '',
  symbolic_text: '',
  source: 'manual',
  review_state: 'draft',
  quality_score: 0.5,
});

const normalizedExpression = computed(() => {
  const symbolic = String(draft.symbolic_text || '').trim();
  if (symbolic) return symbolic.replace(/\s+/g, ' ');
  const text = String(draft.idea_text || '').trim().toLowerCase();
  if (text.includes('funding') && text.includes('momentum')) return 'zscore(funding_rate) * rank(ret_4 / vol_16)';
  if (text.includes('reversal')) return '-rank(ret_4)';
  return 'rank(ret_4 / vol_16)';
});

const submitProposal = () => {
  emit('submit', {
    title: draft.title || normalizedExpression.value.slice(0, 80),
    idea_text: draft.idea_text,
    symbolic_text: normalizedExpression.value,
    source: draft.source,
    review_state: draft.review_state,
    quality_score: draft.quality_score,
  });
};
</script>

<style scoped>
.symbolic-editor {
  display: grid;
  gap: 0.55rem;
  background: linear-gradient(180deg, rgba(0, 52, 65, 0.98), rgba(15, 76, 92, 0.94));
  border-radius: var(--clinical-radius);
  padding: 0.72rem;
  color: #eff1f3;
}

.editor-head,
.editor-actions {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0 0 0.15rem;
  font-family: "Public Sans", sans-serif;
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: rgba(239, 241, 243, 0.68);
}

h3 {
  margin: 0;
  font-family: "Public Sans", sans-serif;
  font-size: 0.98rem;
  font-weight: 900;
  color: #ffffff;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.window-dot {
  width: 0.55rem;
  height: 0.55rem;
  border-radius: 999px;
  display: inline-block;
}

.window-dot.danger { background: var(--clinical-danger); }
.window-dot.warn { background: var(--clinical-warning); }
.window-dot.success { background: var(--clinical-success); }

.editor-grid { display: grid; grid-template-columns: minmax(0, 0.92fr) minmax(0, 1.28fr); gap: 0.55rem; }

.idea-zone,
.formula-zone,
.meta-grid label {
  display: grid;
  gap: 0.35rem;
}

.idea-zone span,
.formula-zone span,
.meta-grid label {
  color: rgba(239, 241, 243, 0.82);
}

textarea,
input,
select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid rgba(182, 235, 254, 0.12);
  border-radius: var(--clinical-radius-sm);
  padding: 0.56rem 0.65rem;
  background: rgba(255, 255, 255, 0.06);
  color: #ffffff;
  font: inherit;
}

textarea::placeholder,
input::placeholder {
  color: rgba(239, 241, 243, 0.36);
}

textarea:focus,
input:focus,
select:focus {
  outline: none;
  border-color: rgba(154, 206, 225, 0.45);
}

.formula-zone textarea {
  min-height: 7.6rem;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.45rem;
}

.normalized-strip {
  display: grid;
  gap: 0.2rem;
  padding: 0.58rem;
  background: rgba(255, 255, 255, 0.08);
  border-radius: var(--clinical-radius-sm);
}

.mono {
  font-family: "JetBrains Mono", monospace;
}

button {
  border: 0;
  border-radius: var(--clinical-radius-sm);
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  font-family: "Public Sans", sans-serif;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  padding: 0.48rem 0.72rem;
}

button:disabled {
  opacity: 0.45;
}

@media (max-width: 1100px) {
  .editor-grid,
  .meta-grid {
    grid-template-columns: 1fr;
  }
}
</style>
