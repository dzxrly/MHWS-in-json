<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import Icon from "./Icon.vue";
import LanguageMenu from "./LanguageMenu.vue";
import SiteButton from "./SiteButton.vue";
import { isDark, toggleTheme } from "../composables/theme";
import { pageHeader } from "../composables/page_header";
import { localPath, messages, useLocale } from "../i18n";

// The information sites are reached from the home page, not from the header.
defineProps({ wide: Boolean, brandLabel: String });
const route = useRoute();
const locale = useLocale();
const { common: copy, seo } = messages(locale);
const title = seo.siteTitle;
const home = localPath(locale, "/");
const isHome = computed(() => route.path === home || route.path === home.slice(0, -1));
const mounted = ref(false);
const dark = computed(() => mounted.value && isDark.value);
onMounted(() => { mounted.value = true; });
</script>

<template>
  <header class="site-header" :class="{ wide, home: isHome, condensed: pageHeader.condensed, tools: pageHeader.tools }">
    <div class="header-inner">
      <a class="site-brand" :href="home" :aria-label="[brandLabel ?? title, copy.home].join(seo.titleSeparator)" :aria-current="isHome ? 'page' : undefined">
        <component :is="isHome ? 'h1' : 'span'" class="brand-name">
          <slot name="brand">{{ title }}</slot>
        </component>
      </a>
      <div class="header-center">
        <span class="header-title" :aria-hidden="!pageHeader.condensed">{{ pageHeader.title }}</span>
        <!-- Pages teleport their search here while condensed. -->
        <div id="header-tools" class="header-tools" />
      </div>
      <div class="header-actions">
        <a
          class="icon-button standard header-repository"
          href="https://github.com/dzxrly/MHWS-in-json"
          target="_blank"
          rel="noopener noreferrer"
          :aria-label="copy.repository"
          ><Icon name="github"
        /></a>
        <SiteButton
          variant="icon"
          :icon="dark ? 'sun' : 'moon'"
          :aria-label="dark ? copy.lightTheme : copy.darkTheme"
          @click="toggleTheme"
        />
        <LanguageMenu />
      </div>
    </div>
  </header>
</template>
