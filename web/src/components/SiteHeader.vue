<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import Icon from "./Icon.vue";
import LanguageMenu from "./LanguageMenu.vue";
import { isDark, toggleTheme } from "../composables/theme";
import { pageHeader } from "../composables/page_header";
import { localPath, messages, useLocale } from "../i18n";

// The information sites are reached from the home page, not from the header.
defineProps({ wide: Boolean });
const route = useRoute();
const locale = useLocale();
const { common: copy, seo } = messages(locale);
const brandLabel = [copy.gameTitle + " Beta " + seo.siteSuffix, copy.home].join(seo.titleSeparator);
const home = localPath(locale, "/");
const isHome = computed(() => route.path === home || route.path === home.slice(0, -1));
const mounted = ref(false);
const dark = computed(() => mounted.value && isDark.value);
onMounted(() => { mounted.value = true; });
</script>

<template>
  <header class="site-header" :class="{ wide, condensed: pageHeader.condensed, tools: pageHeader.tools }">
    <div class="header-inner">
      <a class="site-brand" :href="home" :aria-label="brandLabel" :aria-current="isHome ? 'page' : undefined">
        <component :is="isHome ? 'h1' : 'span'" class="brand-name">
          <span class="brand-game">{{ copy.gameTitle }}&nbsp;<sup class="brand-beta" lang="en">Beta</sup></span> <span class="brand-suffix">{{ seo.siteSuffix }}</span>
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
        <button
          class="icon-button"
          type="button"
          :aria-label="dark ? copy.lightTheme : copy.darkTheme"
          @click="toggleTheme"
        >
          <Icon :name="dark ? 'sun' : 'moon'" />
        </button>
        <LanguageMenu />
      </div>
    </div>
  </header>
</template>
