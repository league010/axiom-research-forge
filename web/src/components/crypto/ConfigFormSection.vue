<template>
  <section class="config-section">
    <header>
      <h3>{{ title }}</h3>
      <p>{{ description }}</p>
    </header>
    <div class="config-grid">
      <SecretInput
        v-for="field in secretFields"
        :key="field.key"
        v-model="draft[field.key]"
        :label="field.label"
        :masked-value="values[field.key]?.value"
        :present="Boolean(values[field.key]?.present)"
      />
      <label v-for="field in inputFields" :key="field.key">
        <span>{{ field.label }}</span>
        <input v-model="draft[field.key]" :placeholder="field.default || field.description" />
        <small>{{ field.description }}</small>
      </label>
      <label v-for="field in textAreaFields" :key="field.key" class="textarea-field">
        <span>{{ field.label }}</span>
        <textarea
          v-model="draft[field.key]"
          :rows="field.rows || 6"
          :placeholder="field.default || field.description"
          class="mono-area"
        />
        <small>{{ field.description }}</small>
      </label>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import SecretInput from './SecretInput.vue';

const props = defineProps({
  title: { type: String, required: true },
  description: { type: String, default: '' },
  fields: { type: Array, default: () => [] },
  values: { type: Object, default: () => ({}) },
  draft: { type: Object, required: true },
});

const secretFields = computed(() => props.fields.filter((field) => field.secret));
const plainFields = computed(() => props.fields.filter((field) => !field.secret));
const inputFields = computed(() => plainFields.value.filter((field) => field.field_type !== 'textarea_json'));
const textAreaFields = computed(() => plainFields.value.filter((field) => field.field_type === 'textarea_json'));
</script>

<style scoped>
.config-section{display:grid;gap:1rem}
.config-section header h3{margin:0;color:#2b261d}
.config-section header p{margin:.2rem 0 0;color:#6a6255}
.config-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.75rem}
label{display:grid;gap:.35rem;color:#5f5547;font-size:.9rem}
input,textarea{width:100%;box-sizing:border-box;border:1px solid rgba(42,30,11,.14);border-radius:.9rem;padding:.72rem .85rem;background:#fffdfa;color:#2c2418;font:inherit}
textarea{resize:vertical;min-height:8rem}
.textarea-field{grid-column:1 / -1}
.mono-area{font-family:"JetBrains Mono",monospace;font-size:.82rem}
small{color:#7b6f60;font-size:.8rem}
@media (max-width:900px){.config-grid{grid-template-columns:1fr}}
</style>
