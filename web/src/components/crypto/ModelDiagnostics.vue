<template>
  <section class="crypto-analysis-card">
    <header class="card-head">
      <div>
        <p class="eyebrow">Model Diagnostics</p>
        <h3>Model diagnostics / 模型分析</h3>
      </div>
      <div class="summary">
        <span class="pill">{{ visibleRuns.length }} runs</span>
        <span class="pill">Best Val {{ formatMetric(bestValidation) }}</span>
        <span class="pill">Best Test {{ formatMetric(bestTest) }}</span>
      </div>
    </header>

    <div v-if="!visibleRuns.length" class="empty-state">
      <strong>No model runs</strong>
      <p>{{ emptyLabel }}</p>
    </div>

    <div v-else class="content-grid">
      <div class="metrics-grid">
        <div class="metric">
          <span>Records</span>
          <strong>{{ visibleRuns.length }}</strong>
        </div>
        <div class="metric">
          <span>Latest Step</span>
          <strong>{{ latestStepLabel }}</strong>
        </div>
        <div class="metric">
          <span>Artifacts</span>
          <strong>{{ artifactCount }}</strong>
        </div>
        <div class="metric">
          <span>Reports</span>
          <strong>{{ reportCount }}</strong>
        </div>
      </div>

      <div class="list">
        <article v-for="item in visibleRuns" :key="itemKey(item)" class="row-card">
          <div class="row-head">
            <div>
              <strong>{{ item.name || item.model_run_id }}</strong>
              <p>{{ item.dataset_id || item.metadata?.family || item.family || '-' }}</p>
            </div>
            <span class="status" :class="tone(item)">{{ item.status || 'unknown' }}</span>
          </div>

          <div class="row-metrics">
            <span>Family {{ item.metadata?.family || item.family || item.model_family || '-' }}</span>
            <span>Budget {{ item.budget_mode || '-' }}</span>
            <span>Val {{ modelMetric(item, ['validation_metric', 'val_metric', 'score']) }}</span>
            <span>Test {{ modelMetric(item, ['test_metric', 'oos_metric', 'sharpe']) }}</span>
          </div>

          <div class="bar">
            <i :style="{ width: metricWidth(modelMetricValue(item, ['validation_metric', 'val_metric', 'score'])) }" />
          </div>

          <p v-if="summaryText(item)" class="summary-text">{{ summaryText(item) }}</p>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  runs: {
    type: Array,
    default: () => [],
  },
  artifacts: {
    type: Array,
    default: () => [],
  },
  reports: {
    type: Array,
    default: () => [],
  },
  limit: {
    type: Number,
    default: 6,
  },
  emptyLabel: {
    type: String,
    default: 'Model diagnostics will populate after backend run records land.',
  },
});

const visibleRuns = computed(() =>
  [...props.runs]
    .sort((left, right) => {
      const leftTime = new Date(left?.updated_at || left?.created_at || 0).getTime();
      const rightTime = new Date(right?.updated_at || right?.created_at || 0).getTime();
      return rightTime - leftTime;
    })
    .slice(0, props.limit),
);

const itemKey = (item) => item?.model_run_id || `${item?.dataset_id || 'model'}-${item?.created_at || JSON.stringify(item)}`;

const modelMetricValue = (item, keys = []) => {
  for (const key of keys) {
    const value = item?.metrics?.[key] ?? item?.[key];
    const number = Number(value);
    if (!Number.isNaN(number)) {
      return number;
    }
  }
  return Number.NaN;
};

const modelMetric = (item, keys = []) => {
  const value = modelMetricValue(item, keys);
  return Number.isNaN(value) ? '-' : value.toFixed(4);
};

const formatMetric = (value) => {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric.toFixed(4) : '-';
};

const metricWidth = (value) => {
  const numeric = Number(value);
  const safe = Number.isFinite(numeric) ? Math.abs(numeric) * 2000 : 4;
  return `${Math.min(100, Math.max(4, safe))}%`;
};

const tone = (item) => {
  const status = String(item?.status || '').toLowerCase();
  if (['succeeded', 'completed', 'approved'].includes(status)) return 'success';
  if (['running', 'queued', 'pending', 'validated'].includes(status)) return 'warn';
  if (['failed', 'canceled', 'rejected'].includes(status)) return 'danger';
  return 'neutral';
};

const bestValidation = computed(() =>
  visibleRuns.value.reduce((best, item) => Math.max(best, modelMetricValue(item, ['validation_metric', 'val_metric', 'score'])), Number.NEGATIVE_INFINITY),
);

const bestTest = computed(() =>
  visibleRuns.value.reduce((best, item) => Math.max(best, modelMetricValue(item, ['test_metric', 'oos_metric', 'sharpe'])), Number.NEGATIVE_INFINITY),
);

const latestStepLabel = computed(() => visibleRuns.value[0]?.current_step || visibleRuns.value[0]?.status || '-');

const artifactCount = computed(() => props.artifacts.length);
const reportCount = computed(() => props.reports.length);

const summaryText = (item) => item?.result_summary || item?.failure_reason || item?.metadata?.result_summary || item?.metadata?.note || '';
</script>

<style scoped>
.crypto-analysis-card {
  display: grid;
  gap: 0.9rem;
}

.card-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.eyebrow {
  margin: 0 0 0.15rem;
  color: #8a5b08;
  font-size: 0.78rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

h3 {
  margin: 0;
  color: #241f17;
  font-size: 1.05rem;
}

.summary {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.pill,
.status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  padding: 0.28rem 0.62rem;
  font-size: 0.8rem;
  font-weight: 700;
}

.pill {
  background: rgba(31, 47, 46, 0.08);
  color: #4f493d;
}

.content-grid {
  display: grid;
  gap: 0.9rem;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.65rem;
}

.metric {
  border: 1px solid rgba(42, 30, 11, 0.12);
  border-radius: 0.95rem;
  padding: 0.72rem 0.82rem;
  background: rgba(255, 247, 235, 0.88);
  display: grid;
  gap: 0.2rem;
}

.metric span,
.row-head p,
.row-metrics,
.summary-text,
.empty-state p {
  margin: 0;
  color: #6b6254;
  font-size: 0.88rem;
}

.list {
  display: grid;
  gap: 0.7rem;
}

.row-card {
  border: 1px solid rgba(42, 30, 11, 0.12);
  border-radius: 1rem;
  padding: 0.9rem;
  background: linear-gradient(180deg, rgba(255, 250, 242, 0.98), rgba(255, 255, 255, 0.98));
  display: grid;
  gap: 0.6rem;
}

.row-head {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  align-items: flex-start;
  flex-wrap: wrap;
}

.row-head strong {
  color: #231b11;
}

.row-metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem 0.8rem;
}

.row-metrics span {
  padding: 0.18rem 0.55rem;
  background: rgba(255, 183, 3, 0.1);
  border-radius: 999px;
}

.bar {
  height: 0.7rem;
  background: rgba(31, 47, 46, 0.08);
  border-radius: 999px;
  overflow: hidden;
}

.bar i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #0d7c66, #ffb703);
}

.status.success {
  background: rgba(46, 164, 79, 0.15);
  color: #1f6d38;
}

.status.warn {
  background: rgba(255, 183, 3, 0.18);
  color: #77500a;
}

.status.danger {
  background: rgba(214, 69, 59, 0.12);
  color: #8b2c24;
}

.status.neutral {
  background: rgba(31, 47, 46, 0.08);
  color: #4f493d;
}

.empty-state {
  border: 1px dashed rgba(42, 30, 11, 0.2);
  border-radius: 1rem;
  padding: 1rem;
  color: #665d4f;
}

.empty-state p {
  margin-top: 0.35rem;
}

@media (max-width: 900px) {
  .metrics-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 640px) {
  .metrics-grid {
    grid-template-columns: 1fr;
  }
}
</style>
