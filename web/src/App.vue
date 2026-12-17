<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
import { SiteFooter, SiteHeader } from "./components";
import { useControlRipple } from "./composables/ripple";
import { DEFAULT_LOCALE, pathLocale, messages } from "./i18n";

const route = useRoute();
useControlRipple();
const locale = computed(() => pathLocale(route.path) ?? DEFAULT_LOCALE);
const copy = computed(() => messages(locale.value));
const neutral = computed(() => route.path === "/");
// Graph pages use the full window width under the header.
const workspace = computed(() => !!route.meta.workspace);
</script>

<template>
  <div class="site-background" aria-hidden="true" />
  <a v-if="!neutral" class="skip-link" href="#main-content">{{ copy.common.skipToContent }}</a>
  <SiteHeader
    v-if="!neutral"
    :key="locale"
    :wide="workspace"
    :brand-label="copy.common.gameTitle + ' Beta ' + copy.seo.siteSuffix"
  >
    <template #brand>
      <span class="brand-game">{{ copy.common.gameTitle }}&nbsp;<sup class="brand-beta" lang="en">Beta</sup></span> <span class="brand-suffix">{{ copy.seo.siteSuffix }}</span>
    </template>
  </SiteHeader>
  <main id="main-content" :class="{ workspace }" tabindex="-1">
    <RouterView :key="locale" />
  </main>
  <SiteFooter v-if="!neutral" :key="locale" />
</template>
