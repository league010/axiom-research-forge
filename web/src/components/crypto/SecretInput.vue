<template>
  <label class="secret-field">
    <span>{{ label }}</span>
    <input
      :value="modelValue"
      :placeholder="placeholder || 'Leave blank to keep existing secret'"
      type="password"
      autocomplete="new-password"
      @input="$emit('update:modelValue', $event.target.value)"
    />
    <small v-if="present">Current: {{ maskedValue || 'configured' }}</small>
  </label>
</template>

<script setup>
defineProps({
  label: { type: String, required: true },
  modelValue: { type: String, default: '' },
  maskedValue: { type: String, default: '' },
  present: { type: Boolean, default: false },
  placeholder: { type: String, default: '' },
});
defineEmits(['update:modelValue']);
</script>

<style scoped>
.secret-field{display:grid;gap:.35rem}
.secret-field small{color:#7b6f60;font-size:.8rem}
</style>
