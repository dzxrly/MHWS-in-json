<script setup lang="ts">
import { ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { LOCALES, localeIds, localPath, pathLocale, rememberLocale, useLocale, type Locale, messages } from "../i18n";
import Icon from "./Icon.vue";

const route = useRoute();
const router = useRouter();
const locale = useLocale();
const label = messages(locale).common.language;
const open = ref(false);
const menu = ref<HTMLElement>();
const trigger = ref<HTMLButtonElement>();

function href(option: Locale) {
  return router.resolve(localPath(option, route.fullPath)).href;
}

function closeWithFocus() {
  open.value = false;
  trigger.value?.focus({ preventScroll: true });
}

function onEscape(event: KeyboardEvent) {
  if (!open.value) return;
  event.preventDefault();
  event.stopPropagation();
  closeWithFocus();
}

function onFocusout(event: FocusEvent) {
  if (!(event.relatedTarget instanceof Node) || !menu.value?.contains(event.relatedTarget)) {
    open.value = false;
  }
}

function choose(event: MouseEvent, option: Locale) {
  rememberLocale(option);
  if (option === pathLocale(route.path) && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    closeWithFocus();
  }
}

watch(() => route.fullPath, () => { open.value = false; });
watch(open, (isOpen, _, onCleanup) => {
  if (!isOpen) return;
  const outside = (event: PointerEvent) => {
    if (menu.value && !event.composedPath().includes(menu.value)) open.value = false;
  };
  document.addEventListener("pointerdown", outside, true);
  onCleanup(() => document.removeEventListener("pointerdown", outside, true));
});
</script>

<template>
  <div ref="menu" class="language-menu" @keydown.esc="onEscape" @focusout="onFocusout">
    <button
      ref="trigger"
      class="icon-button standard language-trigger"
      type="button"
      :aria-label="label"
      :aria-expanded="open"
      :aria-controls="open ? 'language-options' : undefined"
      @click="open = !open"
    >
      <Icon name="translate" />
      <Icon name="chevronDown" class="language-chevron" />
    </button>
    <ul v-if="open" id="language-options" class="language-options" :aria-label="label">
      <li v-for="option in localeIds" :key="option">
        <a
          :href="href(option)"
          :lang="LOCALES[option].tag"
          :hreflang="LOCALES[option].tag"
          :aria-current="option === locale ? 'page' : undefined"
          @click="choose($event, option)"
          @auxclick.middle="rememberLocale(option)"
        >
          <span>{{ messages(option).common.localeName }}</span>
          <Icon v-if="option === locale" name="check" />
        </a>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.language-menu {
  position: relative;
}
.language-trigger {
  width: 58px;
  gap: 3px;
}
.language-chevron {
  width: 15px;
  height: 15px;
  transition: transform var(--dur-spring-fast) var(--spring-fast);
}
.language-trigger[aria-expanded="true"] {
  background: var(--primary-container);
  color: var(--on-primary-container);
}
.language-trigger[aria-expanded="true"] .language-chevron {
  transform: rotate(180deg);
}
.language-options {
  position: absolute;
  inset-block-start: calc(100% + 6px);
  inset-inline-end: 0;
  z-index: 1;
  min-width: 164px;
  margin: 0;
  padding: 4px;
  border-radius: var(--shape-l-plus);
  background: var(--secondary-container);
  color: var(--on-secondary-container);
  box-shadow: var(--shadow-menu);
  font-size: 14px;
  list-style: none;
}
.language-options a {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 44px;
  padding: 6px 12px;
  border-radius: var(--shape-m);
  -webkit-user-select: none;
  user-select: none;
}
.language-options a[aria-current] {
  border-radius: 22px;
  background: color-mix(in srgb, currentColor 12%, transparent);
  font-weight: 650;
}
.language-options a:focus-visible {
  outline-offset: -2px;
}
.language-options a .icon {
  width: 18px;
  height: 18px;
}
@media (hover: hover) {
  .language-options a:not([aria-current]):hover {
    background: color-mix(in srgb, currentColor calc(var(--state-hover) * 100%), transparent);
  }
}
@media (max-width: 479px) {
  .language-trigger {
    width: 52px;
    height: 44px;
  }
}
</style>
