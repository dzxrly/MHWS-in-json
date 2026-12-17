<script setup lang="ts">
import Icon from "./Icon.vue";

const { variant = "tonal" } = defineProps<{
  variant?: "filled" | "tonal" | "outlined" | "text" | "icon";
  icon?: string;
}>();
</script>

<template>
  <button :class="`${variant}-button`" type="button">
    <Icon v-if="icon" :name="icon" />
    <slot />
  </button>
</template>
