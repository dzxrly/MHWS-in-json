<script setup lang="ts">
import { starLabel } from "./format";
import { computed, onMounted, onServerPrefetch, ref, shallowRef, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import type { UseLinkReturn } from "vue-router";
import Icon from "../../components/Icon.vue";
import LoadState from "../../components/LoadState.vue";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { LOCALES, dataPath, documentTitle, messages, translator, useLocale } from "../../i18n";
import { missionFilePath, type Mission } from "./catalog";
import MissionDetails from "./MissionDetails.vue";
import "./missions.css";

const props = defineProps<{ questId: string }>();
const route = useRoute();
const router = useRouter();
const ssr = useSsrDataContext();
const locale = useLocale();
const t = translator(locale, "missions");
const copy = messages(locale).missions;
const questPath = (questId: string) => dataPath(locale, missionFilePath(questId));
const list = new Intl.ListFormat(LOCALES[locale].tag);
const heading = ref<HTMLElement | null>(null);
const catalogError = shallowRef<Error | null>(null);

function initialQuest(): { ready: boolean; quest: Mission | null } {
  const path = questPath(props.questId);
  const preloaded = getPreloadedSlice<Mission>(path, ssr);
  if (preloaded !== undefined) return { ready: true, quest: preloaded };
  const cached = getCachedJson<Mission>(path);
  if (cached) return { ready: true, quest: cached };
  return { ready: false, quest: null };
}

const initial = initialQuest();
const ready = ref(initial.ready);
const quest = shallowRef<Mission | null>(initial.quest);
const title = computed(() => quest.value?.name ?? t(ready.value ? "missing" : "details"));
const listRoute = computed(() => ({ name: "missions", query: route.query }));

onServerPrefetch(async () => {
  const path = questPath(props.questId);
  const loaded = await loadJson<Mission>(path, ssr);
  quest.value = loaded;
  ready.value = true;
  setPreloadedSlice(path, loaded, ssr);
});

async function refreshQuest(questId: string) {
  const path = questPath(questId);
  const cached = getCachedJson<Mission>(path);
  if (cached) {
    quest.value = cached;
    ready.value = true;
    return;
  }
  catalogError.value = null;
  try {
    const loaded = await loadJson<Mission>(path);
    if (questId !== props.questId) return;
    quest.value = loaded;
    ready.value = true;
  } catch (failure) {
    if (questId !== props.questId) return;
    if (failure instanceof Error && failure.message.includes("HTTP 404")) {
      quest.value = null;
      ready.value = true;
    } else if (!ready.value) {
      catalogError.value = failure instanceof Error ? failure : new Error(String(failure));
    }
  }
}

onMounted(() => {
  if (!ready.value) {
    void refreshQuest(props.questId);
  }
  watch(() => props.questId, (questId) => {
    ready.value = false;
    quest.value = null;
    void refreshQuest(questId);
  });
});

usePageHeader(title, heading);
useSeoMeta(() => {
  if (!ready.value) return {};
  if (!quest.value) {
    return {
      title: documentTitle(locale, t("missing"), copy.title),
      description: t("missingId", { id: props.questId }),
      indexable: false,
    };
  }
  const q = quest.value;
  const targetNames = list.format(q.targets.map((target) => target.name).filter(Boolean));
  const soloHps = q.targets
    .flatMap((t) => t.combat?.parties.find((p) => p.players === 1)?.health.map((h) => h.hp) ?? []);
  const minHp = Math.min(...soloHps);
  const maxHp = Math.max(...soloHps);
  const hpText = soloHps.length ? t("soloHealth", { hp: minHp === maxHp ? minHp : `${minHp}–${maxHp}` }) : "";
  const hasMultiHealth = q.targets.some((target) => target.combat?.parties.some(
    (party) => party.players > 1 && party.health.length > 0,
  ));
  const hasActionSpeed = q.targets.some((target) => target.combat?.actions?.some(
    (action) => Object.keys(action.speed).length > 0,
  ));
  const hasRewards = q.rewards.length || q.rankRewards?.length || q.rewardSlots?.length;
  const contents = [
    hasMultiHealth ? t("seoMultiplayer") : "",
    hasActionSpeed ? t("seoActionSpeed") : "",
    hasRewards ? t("seoRewards") : "",
  ].filter(Boolean);
  const contentText = contents.length ? t("seoIncludes", { contents: list.format(contents) }) : "";
  const info = { name: q.name, stars: starLabel(q.rankKey, q.stars), rank: q.rank, type: q.type };
  const summary = [
    t("questSeoLead", info),
    targetNames ? t("seoTargets", { names: targetNames }) : "",
    hpText,
    q.stage ? t("seoStage", { stage: q.stage }) : "",
    contentText,
  ]
    .filter(Boolean)
    .join(copy.seoSummarySeparator);
  const details = soloHps.length ? t(hasRewards ? "healthAndRewards" : "healthOnly")
    : t(hasRewards ? "rewardsOnly" : "details");
  return {
    title: documentTitle(locale, t("questSeoTitle", info), details),
    description: summary + copy.seoSummaryEnd,
    ogType: "article",
    breadcrumbName: q.name,
  };
});

function returnToList(event: MouseEvent, navigate: UseLinkReturn["navigate"]) {
  const back = router.options.history.state.back;
  if (back === router.resolve(listRoute.value).fullPath && event.button === 0 &&
      !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    router.back();
  } else {
    navigate(event);
  }
}
</script>

<template>
  <div class="page missions-page mission-detail-page">
    <RouterLink v-slot="{ href, navigate }" :to="listRoute" custom>
      <a class="text-button mission-back" :href="href" @click="returnToList($event, navigate)">
        <Icon name="back" />{{ t("back") }}
      </a>
    </RouterLink>
    <header ref="heading" class="page-heading mission-heading">
      <p v-if="quest" class="mission-kind">{{ quest.category }} · {{ quest.rank }} · {{ quest.type }}</p>
      <div class="mission-title-row">
        <h1>{{ title }}</h1>
        <span v-if="quest" class="mission-stars">{{ starLabel(quest.rankKey, quest.stars) }}</span>
      </div>
    </header>
    <LoadState v-if="!ready" :error="catalogError" :label="t('loading')" />
    <MissionDetails v-else-if="quest" :key="quest.id" class="surface" :quest="quest" />
    <div v-else class="surface mission-empty">{{ t("missingId", { id: questId }) }}</div>
  </div>
</template>
