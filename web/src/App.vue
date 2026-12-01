<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
import SiteHeader from "./components/SiteHeader.vue";
import SiteFooter from "./components/SiteFooter.vue";
import { useControlRipple } from "./composables/ripple";
import { DEFAULT_LOCALE, pathLocale, messages } from "./i18n";

const route = useRoute();
useControlRipple();
const locale = computed(() => pathLocale(route.path) ?? DEFAULT_LOCALE);
const neutral = computed(() => route.path === "/");
// Graph pages use the full window width under the header.
const workspace = computed(() => !!route.meta.workspace);
</script>

<template>
  <div class="site-background" aria-hidden="true" />
  <a v-if="!neutral" class="skip-link" href="#main-content">{{ messages(locale).common.skipToContent }}</a>
  <SiteHeader v-if="!neutral" :key="locale" :wide="workspace" />
  <main id="main-content" :class="{ workspace }" tabindex="-1">
    <RouterView :key="locale" />
  </main>
  <SiteFooter v-if="!neutral" :key="locale" />
</template>
