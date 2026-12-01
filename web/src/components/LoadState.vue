<script setup lang="ts">
import { useLocale, messages, interpolate } from "../i18n";

defineProps<{ error?: Error | null; label?: string }>();
const copy = messages(useLocale()).common;
</script>

<template>
  <div class="state-panel" role="status">
    <template v-if="error">
      <p>{{ interpolate(copy.loadFailed, { error: error.message }) }}</p>
      <button class="tonal-button" type="button" @click="$router.go(0)">{{ copy.reload }}</button>
    </template>
    <template v-else>
      <div class="progress" aria-hidden="true" />
      <p>{{ label ?? copy.loading }}</p>
    </template>
  </div>
</template>
