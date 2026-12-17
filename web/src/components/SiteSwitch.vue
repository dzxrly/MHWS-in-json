<script setup lang="ts">
const checked = defineModel<boolean>({ required: true });
</script>

<template>
  <label class="switch"><input v-model="checked" type="checkbox" /><slot /></label>
</template>
