<template>
  <section class="grid">
    <div class="panel main">
      <div class="panel-head">
        <div>
          <h2>Research Setup / 实验设计台</h2>
          <p>统一管理样本切分、预算约束、实验模板与 deterministic preview，不直接执行真实 run。</p>
        </div>
        <div class="actions">
          <button class="ghost" :disabled="busy.preview" @click="runPreview">{{ busy.preview ? 'Previewing...' : 'Run Preview / 运行预估' }}</button>
          <button :disabled="loading.research" @click="$emit('create-research-run')">{{ loading.research ? 'Creating...' : 'Create Research Run / 创建研究任务' }}</button>
        </div>
      </div>

      <ExperimentBuilder
        :dataset-id="researchForm.dataset_id"
        :loop-n="researchForm.loop_n"
        :budget-mode="researchForm.budget_mode"
        :max-llm-calls="researchForm.max_llm_calls"
        :train-range="researchForm.train_range"
        :valid-range="researchForm.valid_range"
        :test-range="researchForm.test_range"
        :embargo-days="researchForm.embargo_days"
        :messages="splitMessages"
        @create-research-run="$emit('create-research-run')"
      />

      <div class="two-col">
        <div class="card">
          <h3>Runtime / Budget Estimator</h3>
          <div class="metric-grid">
            <div class="metric"><span>Dataset</span><strong>{{ selectedDataset?.name || researchForm.dataset_id || '-' }}</strong></div>
            <div class="metric"><span>Estimated artifacts</span><strong>{{ preview.estimated_artifacts ?? '-' }}</strong></div>
            <div class="metric"><span>Estimated LLM calls</span><strong>{{ preview.estimated_llm_calls ?? researchForm.max_llm_calls }}</strong></div>
            <div class="metric"><span>Estimated runtime</span><strong>{{ runtimeEstimate }}</strong></div>
          </div>
          <div class="dependency-list">
            <strong>Dependency preview</strong>
            <span :class="pill(preview.dependencies?.dataset_exists)">dataset {{ preview.dependencies?.dataset_exists ? 'ready' : 'missing' }}</span>
            <span :class="pill(preview.dependencies?.materializations)">materialization {{ preview.dependencies?.materializations ? 'ready' : 'missing' }}</span>
            <span :class="pill(preview.dependencies?.data_quality_reports)">quality {{ preview.dependencies?.data_quality_reports ? 'ready' : 'missing' }}</span>
          </div>
        </div>

        <div class="card">
          <h3>Template Library</h3>
          <div class="template-form">
            <label>Title<input v-model="templateForm.title" placeholder="Carry + Momentum baseline" /></label>
            <label>Type<select v-model="templateForm.template_type"><option value="research">research</option><option value="factor">factor</option><option value="model">model</option><option value="paper">paper</option></select></label>
            <div class="actions">
              <button class="ghost" :disabled="busy.templates" @click="loadTemplates">{{ busy.templates ? 'Loading...' : 'Reload / 刷新模板' }}</button>
              <button :disabled="busy.saveTemplate" @click="saveTemplate">{{ busy.saveTemplate ? 'Saving...' : 'Save Template / 保存模板' }}</button>
            </div>
          </div>
          <div v-if="templates.length" class="template-list">
            <article v-for="item in templates.slice(0, 8)" :key="item.template_id" class="template-item">
              <div class="template-head">
                <strong>{{ item.title }}</strong>
                <span class="badge">{{ item.template_type }}</span>
              </div>
              <small>{{ item.updated_at || item.created_at || '-' }}</small>
              <p>loop {{ item.payload?.loop_n ?? '-' }} | budget {{ item.payload?.budget_mode ?? '-' }} | max LLM {{ item.payload?.max_llm_calls ?? '-' }}</p>
            </article>
          </div>
          <div v-else class="empty">No experiment templates yet.</div>
        </div>
      </div>
    </div>

    <aside class="side">
      <div class="panel">
        <SnapshotLineage :lineage="snapshotLineage" />
      </div>
      <div class="panel">
        <h2>Split Validation</h2>
        <VisualSplitPlanner
          :train-range="researchForm.train_range"
          :valid-range="researchForm.valid_range"
          :test-range="researchForm.test_range"
          :embargo-days="researchForm.embargo_days"
          :messages="splitMessages"
        />
      </div>
    </aside>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';

import request from '../../utils/request';
import ExperimentBuilder from './ExperimentBuilder.vue';
import SnapshotLineage from './SnapshotLineage.vue';
import VisualSplitPlanner from './VisualSplitPlanner.vue';

const props = defineProps({
  researchForm: { type: Object, required: true },
  datasets: { type: Array, default: () => [] },
  snapshotLineage: { type: Object, default: () => ({ nodes: [], edges: [] }) },
  splitMessages: { type: Array, default: () => [] },
  loading: { type: Object, required: true },
});

defineEmits(['create-research-run']);

const templates = ref([]);
const preview = ref({ dependencies: {} });
const templateForm = reactive({
  title: '',
  template_type: 'research',
});
const busy = reactive({
  templates: false,
  saveTemplate: false,
  preview: false,
});

const selectedDataset = computed(() => props.datasets.find((item) => item.dataset_id === props.researchForm.dataset_id) || null);
const runtimeEstimate = computed(() => {
  const artifacts = Number(preview.value?.estimated_artifacts || 0);
  if (!artifacts) return '-';
  const minutes = Math.max(1, artifacts * 3);
  return `${minutes} min`;
});

const previewPayload = () => ({
  dataset_id: props.researchForm.dataset_id || undefined,
  loop_n: props.researchForm.loop_n,
  budget_mode: props.researchForm.budget_mode,
  max_llm_calls: props.researchForm.max_llm_calls,
  symbols: selectedDataset.value?.symbols || [],
  data_types: selectedDataset.value?.data_types || [],
});

const templatePayload = () => ({
  dataset_id: props.researchForm.dataset_id,
  loop_n: props.researchForm.loop_n,
  budget_mode: props.researchForm.budget_mode,
  max_llm_calls: props.researchForm.max_llm_calls,
  train_range: props.researchForm.train_range,
  valid_range: props.researchForm.valid_range,
  test_range: props.researchForm.test_range,
  embargo_days: props.researchForm.embargo_days,
});

const loadTemplates = async () => {
  busy.templates = true;
  try {
    const response = await request({ url: '/api/crypto/experiment-templates', method: 'get' });
    templates.value = Array.isArray(response) ? response : response?.experiment_templates || [];
  } finally {
    busy.templates = false;
  }
};

const saveTemplate = async () => {
  busy.saveTemplate = true;
  try {
    const saved = await request({
      url: '/api/crypto/experiment-templates',
      method: 'post',
      headers: { 'Content-Type': 'application/json' },
      data: {
        title: templateForm.title || `Template ${new Date().toISOString().slice(0, 10)}`,
        template_type: templateForm.template_type,
        payload: templatePayload(),
      },
    });
    templates.value = [saved, ...templates.value.filter((item) => item.template_id !== saved.template_id)];
    if (!templateForm.title) {
      templateForm.title = '';
    }
  } finally {
    busy.saveTemplate = false;
  }
};

const runPreview = async () => {
  busy.preview = true;
  try {
    preview.value = await request({
      url: '/api/crypto/research-preview',
      method: 'post',
      headers: { 'Content-Type': 'application/json' },
      data: previewPayload(),
    });
  } finally {
    busy.preview = false;
  }
};

onMounted(async () => {
  await loadTemplates();
  await runPreview();
});

const pill = (ready) => ['pill', ready ? 'ok' : 'warn'];
</script>

<style scoped>
.grid{display:grid;grid-template-columns:minmax(0,1.32fr) minmax(20rem,.68fr);gap:1rem}
.panel{background:rgba(255,255,255,.92);border:1px solid rgba(255,183,3,.18);border-radius:1.2rem;padding:1.1rem;box-shadow:0 12px 32px rgba(63,42,9,.08)}
.main,.side{display:grid;gap:1rem}
.panel-head,.actions,.template-head,.dependency-list{display:flex;gap:.55rem;align-items:flex-start;flex-wrap:wrap}
.panel-head{justify-content:space-between}
.two-col{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem}
.card,.template-item,.empty{border:1px solid rgba(42,30,11,.12);border-radius:1rem;padding:.9rem;background:#fffdfa;display:grid;gap:.5rem}
.metric-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.65rem}
.metric{border-radius:.9rem;background:rgba(255,247,235,.88);padding:.72rem .8rem;display:grid;gap:.2rem}
.metric span,.template-item small,.template-item p,.empty{color:#6a6255}
.template-form{display:grid;gap:.7rem}
.template-list{display:grid;gap:.6rem}
.badge,.pill{display:inline-flex;align-items:center;justify-content:center;border-radius:999px;padding:.22rem .55rem;background:rgba(31,47,46,.08);font-size:.82rem;font-weight:700}
.pill.ok{background:rgba(46,164,79,.12);color:#1f6d38}
.pill.warn{background:rgba(255,183,3,.14);color:#77500a}
label{display:grid;gap:.35rem;color:#5f5547;font-size:.9rem}
input,select{width:100%;box-sizing:border-box;border:1px solid rgba(42,30,11,.14);border-radius:.9rem;padding:.72rem .85rem;background:#fffdfa;color:#2c2418;font:inherit}
button{border:0;border-radius:999px;background:linear-gradient(120deg,#ff7a18,#ffb703);color:#fff;font-weight:800;padding:.62rem .95rem}
button.ghost{background:rgba(255,255,255,.85);color:#4d4437;border:1px solid rgba(75,57,21,.12)}
@media (max-width:1180px){.grid{grid-template-columns:1fr}}
@media (max-width:900px){.two-col,.metric-grid{grid-template-columns:1fr}}
</style>
