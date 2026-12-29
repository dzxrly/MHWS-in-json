<script setup lang="ts" generic="T extends string | number | null">
import { nextTick, ref, useId } from "vue";
import { messages, useLocale } from "../i18n";
import SiteSearch from "./SiteSearch.vue";
import { useSelectOptions, type SelectOption } from "./useSelectOptions";
import { useSelectPopup } from "./useSelectPopup";

defineOptions({ inheritAttrs: false });
const props = defineProps<{
  options: readonly SelectOption<T>[];
  label: string;
  menuAnchor?: HTMLElement | null;
  disabled?: boolean;
  searchable?: boolean;
  id?: string;
}>();
const model = defineModel<T>({ required: true });

const copy = messages(useLocale()).common;
const generatedId = `site-select-${useId()}`;
const listId = `${generatedId}-list`;
const searchField = ref<InstanceType<typeof SiteSearch>>();
const choices = useSelectOptions<T>(props, model, listId);
const { query, selected, disabled, groups, active, current, navigate } = choices;
const { open, show, close, trigger, popup, list } = useSelectPopup(props, choices);

function choose(option: SelectOption<T> | undefined, restoreFocus = false) {
  if (!open.value || !option || option.disabled) return;
  close(restoreFocus);
  if (option.value !== model.value) model.value = option.value;
}

function onKeydown(event: KeyboardEvent) {
  if (event.isComposing || event.ctrlKey || event.metaKey || disabled.value) return;
  const { key } = event;
  const input = searchField.value?.input;
  const editing = event.target === input;
  if (event.keyCode === 229) {
    if (!editing) input?.focus({ preventScroll: true });
    return;
  }
  if (key === "Tab") {
    // The teleported input is outside the trigger's native tab order.
    if (input && !editing && !event.shiftKey) {
      event.preventDefault();
      input.focus({ preventScroll: true });
    } else if (editing && event.shiftKey) {
      event.preventDefault();
      trigger.value?.focus({ preventScroll: true });
    } else if (open.value) {
      close(editing);
    }
    return;
  }
  if (key === "Escape" && open.value) {
    event.preventDefault();
    event.stopPropagation();
    close(true);
    return;
  }

  if (editing && key !== "Enter" && key !== "ArrowDown" && key !== "ArrowUp") return;
  if (key === "Enter" || key === " ") {
    event.preventDefault();
    if (open.value) choose(current.value, true);
    else show();
  } else if (props.searchable && key.length === 1 && !event.altKey) {
    event.preventDefault();
    query.value += key;
    show();
    nextTick(() => searchField.value?.input?.focus({ preventScroll: true }));
  } else if (navigate(event, open.value)) {
    show();
  }
}
</script>

<template>
  <button
    v-bind="$attrs"
    :id="id ?? generatedId"
    ref="trigger"
    class="site-select"
    type="button"
    role="combobox"
    :disabled="disabled"
    :aria-label="label"
    :aria-expanded="open"
    :aria-controls="open ? listId : undefined"
    :aria-activedescendant="active?.id"
    @click="open ? close() : show()"
    @keydown="onKeydown"
  >
    <span class="site-select-caption">
      <slot v-if="selected" name="prefix" :value="selected.value" />{{ selected?.label ?? label }}
    </span>
    <svg class="site-select-chevron" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="m6 9 6 6 6-6" />
    </svg>
  </button>
  <Teleport v-if="open" to="body">
    <div
      ref="popup"
      class="site-select-popup"
      :class="{ 'align-end': menuAnchor }"
    >
      <SiteSearch
        v-if="searchable"
        ref="searchField"
        v-model="query"
        small
        class="site-select-search"
        :label="copy.searchOptions"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded="true"
        :aria-controls="listId"
        :aria-activedescendant="active?.id"
        autocomplete="off"
        @keydown="onKeydown"
      />
      <div
        :id="listId"
        ref="list"
        class="site-select-list"
        role="listbox"
        :aria-label="label"
        @mousedown.prevent
      >
        <div
          v-for="group in groups"
          :key="group.options[0].id"
          class="site-select-group"
          :role="group.label ? 'group' : 'presentation'"
          :aria-label="group.label"
        >
          <div v-if="group.label" class="site-select-group-title" aria-hidden="true">{{ group.label }}</div>
          <div
            v-for="option in group.options"
            :id="option.id"
            :key="option.id"
            class="site-select-option"
            role="option"
            :aria-selected="option.value === model"
            :aria-disabled="option.disabled || undefined"
            :data-active="option === active || undefined"
            @click="choose(option)"
          >
            <svg v-if="option.value === model" class="site-select-check" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="m5 12 4 4L19 6" />
            </svg>
            <span><slot name="prefix" :value="option.value" />{{ option.label }}</span>
          </div>
        </div>
      </div>
      <div v-if="!groups.length" class="site-select-empty" role="status">{{ copy.noMatchingOptions }}</div>
    </div>
  </Teleport>
</template>

<style scoped>
.site-select {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: var(--control-height, 40px);
  min-width: 0;
  max-width: 100%;
  padding: 0 12px;
  appearance: none;
  border: 0;
  border-radius: calc(var(--control-height, 40px) / 2);
  background: var(--select-fill, color-mix(in srgb, var(--primary-container) 72%, transparent));
  color: var(--on-primary-container);
  font-size: 14px;
  font-weight: 600;
  text-align: start;
  transition:
    background-color var(--dur-effects) var(--effects),
    border-radius var(--dur-spring) var(--spring);
}
.site-select:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
  background: var(--select-active-fill, var(--primary-container));
}
.site-select[aria-expanded="true"] {
  border-radius: var(--shape-l);
  background: var(--select-active-fill, var(--primary-container));
}
.site-select:not(:disabled):active {
  border-radius: var(--shape-m);
  transition-duration: var(--dur-press);
  transition-timing-function: var(--effects-fast);
}
.site-select-caption {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.site-select-chevron,
.site-select-check {
  flex: none;
  width: 18px;
  height: 18px;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.site-select-chevron {
  transition: transform var(--dur-spring-fast) var(--spring-fast);
}
.site-select[aria-expanded="true"] .site-select-chevron {
  transform: rotate(180deg);
}
.site-select-popup {
  position: fixed;
  z-index: 60;
  display: flex;
  flex-direction: column;
  padding: 4px;
  border-radius: var(--shape-l-plus);
  background: var(--secondary-container);
  color: var(--on-secondary-container);
  box-shadow: var(--shadow-menu);
  font-size: 14px;
  transform-origin: var(--menu-origin-x, left) top;
  animation: site-select-open var(--dur-effects) var(--emphasized-decelerate) both;
}
.site-select-popup.align-end { --menu-origin-x: right; }
.site-select-popup[data-placement="above"] {
  transform-origin: var(--menu-origin-x, left) bottom;
}
.site-select-search {
  flex: none;
  margin: 4px;
}
@media (pointer: coarse) {
  .site-select-search :deep(input) {
    font-size: 16px;
  }
}
.site-select-list {
  position: relative;
  overflow-y: auto;
  overscroll-behavior: contain;
  -webkit-user-select: none;
  user-select: none;
}
.site-select-empty {
  padding: 12px;
  text-align: center;
}
@keyframes site-select-open {
  from { opacity: 0; transform: scale(0.97); }
  to { opacity: 1; transform: scale(1); }
}
.site-select-group + .site-select-group {
  margin-top: 4px;
  padding-top: 4px;
  border-top: 1px solid color-mix(in srgb, currentColor 12%, transparent);
}
.site-select-group-title {
  padding: 4px 12px 2px 38px;
  font-size: 12px;
  font-weight: 650;
  overflow-wrap: anywhere;
}
.site-select-option {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr);
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 6px 12px;
  border-radius: var(--shape-m);
  cursor: pointer;
  overflow-wrap: anywhere;
  transition:
    border-radius var(--dur-spring) var(--spring),
    background-color var(--dur-effects) var(--effects);
}
.site-select-option > span {
  grid-column: 2;
}
.site-select-option + .site-select-option {
  margin-top: 2px;
}
.site-select-option[aria-selected="true"] {
  border-radius: 22px;
  background: var(--primary-container);
  color: var(--on-primary-container);
  font-weight: 650;
}
.site-select-option[data-active][aria-selected="false"] {
  background: color-mix(in srgb, var(--primary) 18%, transparent);
}
.site-select-option[aria-disabled="true"] {
  opacity: 0.4;
  cursor: default;
}
@media (hover: hover) {
  .site-select:not(:disabled):hover {
    background: var(--select-active-fill, var(--primary-container));
  }
  .site-select-option[aria-selected="false"]:not([aria-disabled="true"], [data-active]):hover {
    background: color-mix(in srgb, currentColor calc(var(--state-hover) * 100%), transparent);
  }
}
@media (forced-colors: active) {
  .site-select-option[aria-selected="true"] {
    forced-color-adjust: none;
    background: Highlight;
    color: HighlightText;
  }
  .site-select-option[data-active][aria-selected="false"] {
    forced-color-adjust: none;
    background: CanvasText;
    color: Canvas;
  }
  .site-select-option[aria-disabled="true"] {
    opacity: 1;
    background: Canvas;
    color: GrayText;
  }
}
@media (prefers-reduced-motion: reduce) {
  .site-select,
  .site-select-chevron,
  .site-select-option {
    transition: none;
  }
  .site-select-popup {
    animation: none;
  }
}
</style>
