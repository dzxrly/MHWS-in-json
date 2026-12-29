<script setup lang="ts">
import { computed, onMounted, onServerPrefetch, ref } from "vue";
import { Icon, LoadState, MonsterIcon, SiteCard, SiteSearch } from "../../components";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { pageHeader, usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { dataPath, useLocale, monsterTranslator } from "../../i18n";
import { monsterDisplayName } from "./localize";
import type { MonsterIndex } from "./types";

const locale = useLocale();
const t = monsterTranslator(locale);
const indexPath = dataPath(locale, "enemy_battle_logic/index.json");
const ssr = useSsrDataContext();
const index = ref<MonsterIndex | null>(
  getPreloadedSlice<MonsterIndex>(indexPath, ssr) ??
    getCachedJson<MonsterIndex>(indexPath) ??
    null,
);
const error = ref<Error | null>(null);
const query = ref("");
const toolbar = ref<HTMLElement>();
const search = ref<InstanceType<typeof SiteSearch>>();
usePageHeader(t("title"), toolbar, { tools: true, focusTarget: computed(() => search.value?.input) });
useSeoMeta(() => index.value ? {
  description: t("indexSeo", index.value.monsters.length),
} : {});

onServerPrefetch(async () => {
  const data = await loadJson<MonsterIndex>(indexPath, ssr);
  setPreloadedSlice(indexPath, data, ssr);
  index.value = data;
});

onMounted(() => {
  if (!index.value) {
    loadJson<MonsterIndex>(indexPath).then(
      (data) => (index.value = data),
      (failure: unknown) => (error.value = failure instanceof Error ? failure : new Error(String(failure))),
    );
  }
});

const shown = computed(() => {
  const text = query.value.trim().toLocaleLowerCase();
  const monsters = index.value?.monsters ?? [];
  return text
    ? monsters.filter((monster) => {
      const name = monster.logicStatus === "missing"
        ? monsterDisplayName(monster)
        : `${monster.enemyName} ${monster.enemyId}`;
      return name.toLocaleLowerCase().includes(text);
    })
    : monsters;
});
</script>

<template>
  <div class="page">
    <div class="page-heading">
      <div>
        <h1>{{ t("title") }}</h1>
      </div>
    </div>
    <LoadState v-if="!index" :error="error" />
    <template v-else>
      <div ref="toolbar" class="toolbar">
        <div class="search-slot">
          <Teleport to="#header-tools" :disabled="!pageHeader.condensed" defer>
            <SiteSearch ref="search" v-model="query" :label="t('searchMonsters')" autocomplete="off" />
          </Teleport>
        </div>
        <span class="count-label" aria-live="polite">{{
          query.trim() ? `${shown.length} / ${index.monsters.length}` : t("entryCount", index.monsters.length)
        }}</span>
      </div>
      <p v-if="!index.releaseReady" class="preview-note">{{ t("preview") }}</p>
      <p v-if="index.monsters.some((monster) => monster.logicStatus === 'missing')" class="source-note">{{ t("musicInference") }}</p>
      <ul class="monster-grid">
        <li v-for="monster in shown" :key="monster.enemyId">
          <SiteCard class="monster-card" :to="{ name: 'monster', params: { enemyId: monster.enemyId } }">
            <span class="monster-heading">
              <MonsterIcon :target="monster" />
              <span class="monster-name">
                <span v-if="monster.logicStatus !== 'missing'" class="monster-id mono">{{ monster.enemyId }}</span>
                <span class="card-title">{{ monsterDisplayName(monster) }}</span>
              </span>
            </span>
            <span class="monster-stats">
              <span v-if="monster.logicStatus === 'missing'">{{ t("missingLogic") }}</span>
              <template v-else>
                <span v-if="monster.behaviorTables">{{ t("tableCount", monster.behaviorTables) }}</span>
                <span v-if="monster.actions">{{ t("actionCount", monster.actions) }}</span>
              </template>
              <span class="card-arrow" aria-hidden="true"><Icon name="arrow" /></span>
            </span>
          </SiteCard>
        </li>
      </ul>
      <p v-if="!shown.length" class="empty-state">{{ t("noMonsters") }}</p>
    </template>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 20px;
}
/* Keeps the row's height while the search sits in the header. */
.search-slot {
  flex: 0 1 420px;
  min-height: 48px;
}
:global(.header-tools .search-field) {
  width: min(420px, 100%);
}
.preview-note {
  margin-bottom: 20px;
  padding: 12px 20px;
  border-radius: var(--shape-l-plus);
  background: var(--error-container);
  color: var(--on-error-container);
}
.source-note {
  margin-bottom: 16px;
  color: var(--on-surface-variant);
}
.monster-grid {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr));
  gap: 16px;
}
.monster-card {
  height: 100%;
  padding: 20px 20px 16px 22px;
}
.monster-heading {
  display: flex;
  align-items: center;
  gap: 12px;
}
.monster-name {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 2px;
}
.monster-id {
  font-size: 12px;
  color: var(--on-surface-variant);
}
.monster-stats {
  margin-top: auto;
  padding-top: 12px;
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  font-size: 13px;
  color: var(--on-surface-variant);
}
.monster-stats .card-arrow {
  margin-left: auto;
}
@media (max-width: 559px) {
  .monster-grid {
    gap: 10px;
  }
  .monster-card {
    --monster-size: 42px;
    padding: 14px 14px 12px;
  }
  .monster-stats {
    padding-top: 6px;
  }
}
</style>
