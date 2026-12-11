<script setup lang="ts">
import { starLabel } from "./format";
import { computed, onMounted, onServerPrefetch, ref, shallowRef } from "vue";
import { useRoute, useRouter } from "vue-router";
import Icon from "../../components/Icon.vue";
import LoadState from "../../components/LoadState.vue";
import SiteCard from "../../components/SiteCard.vue";
import SiteSelect from "../../components/SiteSelect.vue";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { LOCALES, dataPath, translator, useLocale } from "../../i18n";
import MonsterIcon from "./MonsterIcon.vue";
import { MISSION_INDEX_PATH, type MissionListCatalog, type MissionListTarget } from "./catalog";
import { targetName } from "./format";
import "./missions.css";

const route = useRoute();
const router = useRouter();
const ssr = useSsrDataContext();
const locale = useLocale();
const t = translator(locale, "missions");
const title = t("title");
const indexPath = dataPath(locale, MISSION_INDEX_PATH);
const targetList = new Intl.ListFormat(LOCALES[locale].tag, { type: "unit" });
const displayTarget = (target: MissionListTarget) => targetName(target, t);
const catalog = shallowRef<MissionListCatalog | null>(
  getPreloadedSlice<MissionListCatalog>(indexPath, ssr) ??
    getCachedJson<MissionListCatalog>(indexPath) ??
    null,
);
const catalogError = shallowRef<Error | null>(null);
const heading = ref<HTMLElement | null>(null);
const filters = ref<HTMLElement | null>(null);
usePageHeader(title, heading);
useSeoMeta(() => catalog.value ? {
  description: t("listDescription", { count: catalog.value.quests.length }),
} : {});

onServerPrefetch(async () => {
  const data = await loadJson<MissionListCatalog>(indexPath, ssr);
  setPreloadedSlice(indexPath, data, ssr);
  catalog.value = data;
});

onMounted(() => {
  if (!catalog.value) {
    loadJson<MissionListCatalog>(indexPath).then(
      (data) => {
        catalog.value = data;
      },
      (failure: unknown) => {
        catalogError.value = failure instanceof Error ? failure : new Error(String(failure));
      },
    );
  }
});

const legacyCategories: Readonly<Record<string, string>> = {
  关键任务: "MAINSTORY",
  自由任务: "FREEQUEST",
  活动任务: "STREAM_EVENTQUEST",
  斗技大会任务: "TOURNAMENTQUEST",
  挑战任务: "STREAM_CHALLENGEQUEST",
  自由挑战任务: "TA_FREEQUEST",
};
const legacyRanks: Readonly<Record<string, string>> = { 下位: "low", 上位: "high" };

function filterParam(key: "category" | "q" | "stars" | "state", legacy?: Readonly<Record<string, string>>) {
  return computed<string>({
    get: () => {
      const value = route.query[key];
      if (typeof value !== "string") return "";
      return legacy && Object.hasOwn(legacy, value) ? legacy[value] : value;
    },
    set: (value) => router.replace({ query: { ...route.query, [key]: value || undefined } }),
  });
}
const category = filterParam("category", legacyCategories);
const query = filterParam("q");
const difficulty = filterParam("stars", legacyRanks);
const state = filterParam("state");
const difficultyOptions = computed(() => {
  const options: { value: string; label: string; group?: string }[] = [{ value: "", label: t("allStars") }];
  for (const rank of ["low", "high", "master"] as const) {
    const rows = catalog.value?.quests.filter(quest => quest.rankKey === rank) ?? [];
    if (!rows.length) continue;
    const group = rows[0].rank;
    options.push({ value: rank, label: t("allRank", { rank: group }), group });
    for (const stars of [...new Set(rows.map(quest => quest.stars))].sort((a, b) => b - a)) {
      options.push({ value: String(stars), label: starLabel(rank, stars), group });
    }
  }
  return options;
});
const stateOptions = [
  { value: "", label: t("allTargets") },
  { value: "NONE", label: t("normalForm") },
  { value: "NORMAL", label: t("tempered") },
  { value: "KING", label: t("archTempered") },
];

const quests = computed(() => catalog.value?.quests ?? []);
const categories = computed(() => [{ key: "", label: t("allQuests") }, ...(catalog.value?.categories ?? [])]);
const categoryLabel = computed(() => categories.value.find(({ key }) => key === category.value)?.label ?? t("allQuests"));
const counts = computed(() => {
  const result = new Map<string, number>();
  for (const quest of quests.value) result.set(quest.categoryKey, (result.get(quest.categoryKey) || 0) + 1);
  return result;
});
const filtered = computed(() => {
  const language = LOCALES[locale].tag;
  const text = query.value.trim().toLocaleLowerCase(language);
  const matches = quests.value.filter((quest) =>
    (!category.value || category.value === quest.categoryKey) &&
    (!difficulty.value || difficulty.value === quest.rankKey || difficulty.value === String(quest.stars)) &&
    (!state.value || quest.targets.some((target) => target.id && target.state === state.value)) &&
    (!text || [quest.name, quest.category, quest.type, quest.id, quest.stage, ...quest.targets.map(displayTarget)]
      .some((part) => part?.toLocaleLowerCase(language).includes(text))),
  );
  return matches.sort((a, b) => b.stars - a.stars);
});

</script>

<template>
  <div class="page missions-page">
    <header ref="heading" class="page-heading mission-list-heading">
      <h1>{{ title }}</h1>
      <span v-if="catalog" class="count-label">{{ t(catalog.quests.length === 1 ? "singleQuest" : "questCount", { count: catalog.quests.length }) }}</span>
    </header>
    <LoadState v-if="!catalog" :error="catalogError" :label="t('loading')" />
    <div v-else class="mission-layout">
      <aside class="mission-nav surface">
        <h2>{{ t("questCategories") }}</h2>
        <nav :aria-label="t('inGameCategories')">
          <button v-for="{ key, label } in categories" :key="key" class="nav-option" type="button"
            :aria-pressed="category === key" @click="category = key">
            <span>{{ label }}</span>
            <span class="count">{{ key ? counts.get(key) : catalog.quests.length }}</span>
          </button>
        </nav>
      </aside>
      <section class="mission-board" :aria-label="t('questList')">
        <div class="mission-toolbar">
          <label class="search-field small">
            <Icon name="search" />
            <input v-model="query" type="search" :placeholder="t('search')" :aria-label="t('search')" autocomplete="off" />
          </label>
          <div ref="filters" class="mission-filters">
            <SiteSelect v-model="difficulty" :label="t('rankAndStars')" :options="difficultyOptions" :menu-anchor="filters" />
            <SiteSelect v-model="state" :label="t('targetForm')" :options="stateOptions" :menu-anchor="filters" />
          </div>
        </div>
        <div class="mission-section-heading">
          <h2>{{ categoryLabel }}</h2>
          <output aria-live="polite">{{ t(filtered.length === 1 ? "singleResult" : "resultCount", { count: filtered.length }) }}</output>
          <button v-if="query || state || difficulty" class="text-button filter-reset" type="button" @click="router.replace({ query: { category: category || undefined } })">{{ t("clearFilters") }}</button>
        </div>
        <ul v-if="filtered.length" class="mission-cards">
          <li v-for="quest in filtered" :key="quest.id">
            <SiteCard class="mission-card"
              :to="{ name: 'mission', params: { questId: quest.id }, query: route.query }"
              :aria-label="t('cardLabel', { name: quest.name, stars: starLabel(quest.rankKey, quest.stars), targets: targetList.format(quest.targets.map(displayTarget)) })">
              <span class="card-icons" :class="{ multiple: quest.targets.length > 1 }">
                <MonsterIcon v-for="(target, i) in quest.targets.filter((item) => item.id)" :key="i" :target="target" :title="displayTarget(target)" />
              </span>
              <span class="mission-stars">{{ starLabel(quest.rankKey, quest.stars) }}</span>
              <strong class="card-title" :style="{ '--title-characters': Array.from(quest.name).length }">{{ quest.name }}</strong>
            </SiteCard>
          </li>
        </ul>
        <div v-else class="mission-empty">
          <p>{{ t("noResults") }}</p>
          <button type="button" class="tonal-button" @click="router.replace({ query: {} })">{{ t("viewAll") }}</button>
        </div>
      </section>
    </div>
  </div>
</template>
