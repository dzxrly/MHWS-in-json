<script setup lang="ts">
import { useSeoMeta } from "../composables/seo";
import { DEFAULT_LOCALE, LOCALES, documentTitle, localPath, localeIds, messages, rememberLocale } from "../i18n";

const titleLocale = "en";
const title = messages(titleLocale).common.gameTitle;
const copy = messages(DEFAULT_LOCALE);
const navLabel = copy.common.languageSelection;

useSeoMeta({
  title: documentTitle(DEFAULT_LOCALE, navLabel),
  description: copy.seo.languageSelectionDescription,
});
</script>

<template>
  <section class="language-landing">
    <h1 :lang="LOCALES[titleLocale].tag">{{ title }}</h1>
    <nav :aria-label="navLabel">
      <a v-for="locale in localeIds" :key="locale" class="tonal-button"
        :href="localPath(locale, '/')" :lang="LOCALES[locale].tag" :hreflang="LOCALES[locale].tag"
        @click="rememberLocale(locale)">{{ messages(locale).common.localeName }}</a>
    </nav>
  </section>
</template>

<style scoped>
.language-landing { display: grid; justify-items: center; gap: 1.5rem; padding: 2rem 0; }
.language-landing nav { display: flex; justify-content: center; flex-wrap: wrap; gap: 12px; }
</style>
