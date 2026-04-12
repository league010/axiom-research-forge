<template>
  <section class="proposal-board">
    <header class="board-head">
      <div>
        <p class="eyebrow">Proposal Board</p>
        <h3>Candidate Factor Board</h3>
      </div>
      <span class="chip">{{ proposals.length }} proposals</span>
    </header>

    <div v-if="!proposals.length" class="empty-state">
      <strong>No factor proposals yet</strong>
      <span>Saved symbolic proposals will appear here with review state and shortlist signals.</span>
    </div>

    <div v-else class="board-grid">
      <article v-for="item in proposals.slice(0, limit)" :key="item.proposal_id" class="proposal-card">
        <div class="top-line">
          <div>
            <strong class="two-line-clamp">{{ item.title || item.symbolic_text || item.proposal_id }}</strong>
            <p class="two-line-clamp">{{ item.idea_text || item.symbolic_text }}</p>
          </div>
          <span :class="['status', tone(item.review_state)]">{{ item.review_state || 'draft' }}</span>
        </div>

        <div class="meta-strip">
          <span>source {{ item.source || '-' }}</span>
          <span>shortlist {{ item.shortlist_state || '-' }}</span>
          <span class="mono">quality {{ fmt(item.quality_score) }}</span>
        </div>

        <div class="token-cloud">
          <span v-for="token in (item.expression_tree?.tokens || []).slice(0, 12)" :key="`${item.proposal_id}-${token}`">{{ token }}</span>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup>
defineProps({
  proposals: { type: Array, default: () => [] },
  limit: { type: Number, default: 8 },
});

const fmt = (value) => (value === undefined || value === null || Number.isNaN(Number(value)) ? '-' : Number(value).toFixed(2));
const tone = (state) => {
  const value = String(state || '').toLowerCase();
  if (['shortlist', 'approved'].includes(value)) return 'success';
  if (['review', 'candidate'].includes(value)) return 'warn';
  if (['reject', 'rejected'].includes(value)) return 'danger';
  return 'neutral';
};
</script>

<style scoped>
.proposal-board { display: grid; gap: 0.55rem; }

.board-head,
.top-line,
.meta-strip,
.token-cloud {
  display: flex;
  gap: 0.55rem;
  align-items: flex-start;
  flex-wrap: wrap;
  justify-content: space-between;
}

.eyebrow {
  margin: 0 0 0.15rem;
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

.chip,
.status,
.token-cloud span,
.meta-strip span {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--clinical-radius-sm);
  padding: 0.22rem 0.55rem;
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.chip {
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
}

.board-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.48rem; }

.proposal-card,
.empty-state {
  display: grid;
  gap: 0.42rem;
  padding: 0.62rem;
  background: var(--clinical-surface-lowest);
  border-radius: var(--clinical-radius-sm);
}

.proposal-card strong {
  color: var(--clinical-text);
}

.proposal-card p,
.empty-state span {
  margin: 0.25rem 0 0;
  color: var(--clinical-text-muted);
  line-height: 1.35;
  font-size: 0.8rem;
}

.meta-strip span {
  background: rgba(15, 76, 92, 0.08);
  color: var(--clinical-text-muted);
}

.token-cloud {
  justify-content: flex-start;
}

.token-cloud span {
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
}

.status.success {
  background: rgba(16, 185, 129, 0.14);
  color: var(--clinical-success);
}

.status.warn {
  background: rgba(245, 158, 11, 0.16);
  color: var(--clinical-warning);
}

.status.danger {
  background: rgba(239, 68, 68, 0.12);
  color: var(--clinical-danger);
}

.status.neutral {
  background: var(--clinical-surface-container);
  color: var(--clinical-text-muted);
}

.mono {
  font-family: "JetBrains Mono", monospace;
}

@media (max-width: 900px) {
  .board-grid {
    grid-template-columns: 1fr;
  }
}
</style>
