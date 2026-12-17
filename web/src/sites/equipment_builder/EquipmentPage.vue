<script setup lang="ts">
import { onMounted, ref, shallowRef } from "vue";
import { LoadState } from "../../components";
import { loadJson } from "../../composables/data";
import { usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { dataPath, documentTitle, messages, useLocale } from "../../i18n";
import Builder from "./Builder.vue";
import type { Data, Labels } from "./types";
import "./builder.css";

const locale = useLocale();
const copy = messages(locale).equipment_builder;
const heading = ref<HTMLElement | null>(null);
usePageHeader(copy.title, heading);
useSeoMeta({ title: documentTitle(locale, copy.title), description: copy.description, indexable: true });

const loaded = shallowRef<[Data, Labels]>();
const error = shallowRef<Error>();
onMounted(async () => {
  try {
    loaded.value = await Promise.all([
      loadJson<Data>("equipment_builder/data.json"),
      loadJson<Labels>(dataPath(locale, "equipment_builder/index.json")),
    ]);
  } catch (reason) {
    error.value = reason instanceof Error ? reason : new Error(String(reason));
  }
});
</script>

<template>
  <div class="page builder">
    <div ref="heading" class="page-heading">
      <h1>{{ copy.title }}</h1>
      <div id="equipment-backup" />
    </div>
    <Builder v-if="loaded" :data="loaded[0]" :labels="loaded[1]" />
    <template v-else>
      <p class="lede">{{ copy.description }}</p>
      <LoadState :error="error" />
    </template>
  </div>
</template>
