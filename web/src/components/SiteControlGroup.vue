<script setup lang="ts">
const { layout = "row" } = defineProps<{
  layout?: "row" | "equal" | "joined";
}>();
</script>

<template>
  <div class="site-control-group" :data-layout="layout">
    <slot />
  </div>
</template>

<style scoped>
.site-control-group {
  --control-height: 40px;
  display: flex;
  align-items: center;
  min-width: 0;
  max-width: 100%;
  gap: 8px;
}
.site-control-group[data-layout="row"] {
  flex-wrap: wrap;
}
.site-control-group[data-layout="row"] > :deep(.search-field) {
  flex: 1 1 190px;
}
.site-control-group[data-layout="equal"] {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
}
.site-control-group[data-layout="equal"] > :deep(*) {
  min-width: 0;
  width: 100%;
}
.site-control-group[data-layout="joined"] {
  --control-height: 36px;
  --select-fill: transparent;
  --select-active-fill: transparent;
  display: inline-flex;
  flex: none;
  gap: 0;
  border-radius: calc(var(--control-height) / 2);
  color: var(--on-primary-container);
  background: color-mix(in srgb, var(--primary-container) 72%, transparent);
  transition:
    background-color var(--dur-effects) var(--effects),
    border-radius var(--dur-spring) var(--spring);
}
.site-control-group[data-layout="joined"] > :deep(.site-select) {
  gap: 2px;
  padding: 0 5px 0 7px;
  font-size: 13px;
}
.site-control-group[data-layout="joined"] > :deep(.site-select .site-select-chevron) {
  width: 14px;
  height: 14px;
}
.site-control-group[data-layout="joined"] > :deep(.icon-button) {
  background: transparent;
  color: inherit;
}
.site-control-group[data-layout="joined"] > :deep(.icon-button::before) {
  content: none;
}
.site-control-group[data-layout="joined"]:has(> :is(:focus-visible, [aria-expanded="true"])) {
  background: var(--primary-container);
}
@media (hover: hover) {
  .site-control-group[data-layout="joined"]:hover {
    background: var(--primary-container);
  }
}
.site-control-group[data-layout="joined"]:has(> button:not(:disabled):active) {
  background: var(--primary-container);
  border-radius: var(--shape-m);
  transition-duration: var(--dur-press);
  transition-timing-function: var(--effects-fast);
}
</style>
