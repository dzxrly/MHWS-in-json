<script setup lang="ts">
withDefaults(defineProps<{ small?: boolean; pressed?: boolean }>(), { pressed: undefined });
</script>

<template>
  <button class="chip" :class="{ small }" type="button" :aria-pressed="pressed">
    <slot />
  </button>
</template>
