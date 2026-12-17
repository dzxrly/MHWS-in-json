<script setup lang="ts">
import { ref, type HTMLAttributes } from "vue";
import Icon from "./Icon.vue";

defineOptions({ inheritAttrs: false });
const props = defineProps<{
  label: string;
  small?: boolean;
  class?: HTMLAttributes["class"];
  style?: HTMLAttributes["style"];
}>();
const query = defineModel<string>({ required: true });
const input = ref<HTMLInputElement>();
defineExpose({ input });
</script>

<template>
  <label class="search-field" :class="[{ small }, props.class]" :style="props.style">
    <Icon name="search" />
    <input ref="input" v-model="query" type="search" :placeholder="label" :aria-label="label" v-bind="$attrs" />
  </label>
</template>
