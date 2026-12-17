<script setup lang="ts">
import { useLocale, messages, interpolate } from "../i18n";
import SiteButton from "./SiteButton.vue";

defineProps<{ error?: Error | null; label?: string }>();
const copy = messages(useLocale()).common;
</script>

<template>
  <div class="state-panel" role="status">
    <template v-if="error">
      <p>{{ interpolate(copy.loadFailed, { error: error.message }) }}</p>
      <SiteButton @click="$router.go(0)">{{ copy.reload }}</SiteButton>
    </template>
    <template v-else>
      <div class="progress" aria-hidden="true" />
      <p>{{ label ?? copy.loading }}</p>
    </template>
  </div>
</template>
