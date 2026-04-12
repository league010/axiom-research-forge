<template>
  <section class="crypto-analysis-card">
    <header class="card-head">
      <div>
        <p class="eyebrow">Factor Diagnostics</p>
        <h3>Factor diagnostics / 因子分析</h3>
      </div>
      <div class="summary">
        <span class="pill">{{ visibleBacktests.length }} backtests</span>
        <span class="pill">Best IC {{ formatMetric(bestRankIc) }}</span>
        <span class="pill">Best Sharpe {{ formatMetric(bestSharpe) }}</span>
      </div>
    </header>

    <div v-if="!visibleBacktests.length" class="empty-state">
      <strong>No backtest artifacts</strong>
      <p>{{ emptyLabel }}</p>
    </div>

    <div v-else class="content-grid">
      <div class="metrics-grid">
        <div class="metric">
          <span>Records</span>
          <strong>{{ visibleBacktests.length }}</strong>
        </div>
        <div class="metric">
          <span>Avg RankIC</span>
          <strong>{{ formatMetric(avgRankIc) }}</strong>
        </div>
        <div class="metric">
          <span>Median Turnover</span>
          <strong>{{ formatMetric(medianTurnover) }}</strong>
        </div>
        <div class="metric">
          <span>Latest Artifact</span>
          <strong>{{ latestArtifactLabel }}</strong>
        </div>
      </div>

      <div class="list">
        <article v-for="item in visibleBacktests" :key="itemKey(item)" class="row-card">
          <div class="row-head">
            <div>
              <strong>{{ item.strategy_id || item.backtest_id }}</strong>
              <p>{{ item.dataset_id || item.frequency || '-' }}</p>
            </div>
            <span class="status" :class="tone(item)">
              {{ item.metrics?.rank_ic !== undefined ? 'diagnosed' : item.status || 'unknown' }}
            </span>
          </div>

          <div class="row-metrics">
            <span>Sharpe {{ formatMetric(item.metrics?.sharpe) }}</span>
            <span>AnnRet {{ formatMetric(item.metrics?.annualized_return_net) }}</span>
            <span>RankIC {{ formatMetric(item.metrics?.rank_ic) }}</span>
            <span>Turnover {{ formatMetric(item.metrics?.turnover) }}</span>
          </div>

          <div class="bar">
            <i :style="{ width: metricWidth(item.metrics?.rank_ic) }" />
          </div>

          <p v-if="item.artifact_path || item.metadata?.artifact_path" class="path">
            Artifact {{ item.artifact_path || item.metadata?.artifact_path }}
          </p>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  backtests: {
    type: Array,
    default: () => [],
  },
  limit: {
    type: Number,
    default: 6,
  },
  emptyLabel: {
    type: String,
    default: 'Backtests will appear here once the backend exposes them.',
  },
});

const visibleBacktests = computed(() =>
  [...props.backtests]
    .sort((left, right) => {
      const leftScore = Number(left?.metrics?.rank_ic ?? -Infinity);
      const rightScore = Number(right?.metrics?.rank_ic ?? -Infinity);
      return rightScore - leftScore;
    })
    .slice(0, props.limit),
);

const itemKey = (item) => item?.backtest_id || `${item?.strategy_id || 'backtest'}-${item?.created_at || item?.dataset_id || JSON.stringify(item)}`;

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
  const sharpe = Number(item?.metrics?.sharpe ?? 0);
  if (sharpe >= 1.5) return 'success';
  if (sharpe >= 0.8) return 'warn';
  if (sharpe < 0) return 'danger';
  return 'neutral';
};

const bestRankIc = computed(() =>
  visibleBacktests.value.reduce((best, item) => Math.max(best, Number(item?.metrics?.rank_ic ?? Number.NEGATIVE_INFINITY)), Number.NEGATIVE_INFINITY),
);

const bestSharpe = computed(() =>
  visibleBacktests.value.reduce((best, item) => Math.max(best, Number(item?.metrics?.sharpe ?? Number.NEGATIVE_INFINITY)), Number.NEGATIVE_INFINITY),
);

const avgRankIc = computed(() => {
  const values = visibleBacktests.value.map((item) => Number(item?.metrics?.rank_ic)).filter((value) => !Number.isNaN(value));
  if (!values.length) return Number.NaN;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
});

const medianTurnover = computed(() => {
  const values = visibleBacktests.value.map((item) => Number(item?.metrics?.turnover)).filter((value) => !Number.isNaN(value)).sort((a, b) => a - b);
  if (!values.length) return Number.NaN;
  const mid = Math.floor(values.length / 2);
  return values.length % 2 === 0 ? (values[mid - 1] + values[mid]) / 2 : values[mid];
});

const latestArtifactLabel = computed(() => {
  const item = visibleBacktests.value[0];
  return item?.artifact_path || item?.metadata?.artifact_path || item?.backtest_id || '-';
});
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
.path,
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
