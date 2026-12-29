<script setup lang="ts">
import { computed, onMounted, onServerPrefetch, ref, shallowRef } from "vue";
import { useRouter } from "vue-router";
import { Icon, LoadState, SiteSearch } from "../../components";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { dataPath, documentTitle, interpolate, messages, useLocale } from "../../i18n";
import AmmoComparison from "./AmmoComparison.vue";
import AmmoLabel from "./AmmoIcon.vue";
import type { Ammo, AmmoData, AmmoEntry, AmmoIndex } from "./types";

interface PageData {
  entries: AmmoEntry[];
  labels: AmmoIndex["labels"];
  aimRate: number;
  ammo?: Ammo;
}

const props = defineProps<{ ammoId?: string }>();
const router = useRouter();
const locale = useLocale();
const copy = messages(locale).bowgun_ammo;
const indexPath = dataPath(locale, "bowgun_ammo/index.json");
const dataFile = "bowgun_ammo/data.json";
const ssr = useSsrDataContext();
const preloadKey = `ammo:${locale}:${props.ammoId ?? ""}`;
const initial = getPreloadedSlice<PageData>(preloadKey, ssr);
const index = shallowRef(getCachedJson<AmmoIndex>(indexPath));
const data = shallowRef(getCachedJson<AmmoData>(dataFile));
const error = shallowRef<Error | null>(null);
const entries = computed(() => {
  if (!index.value || !data.value) return initial?.entries ?? [];
  const byId = new Map(data.value.ammo.map((item) => [item.id, item]));
  return index.value.ammo.map((item) => {
    const { group, icon } = byId.get(item.id)!;
    return { ...item, group, icon };
  });
});
const labels = computed(() => index.value?.labels ?? initial?.labels);
const ready = computed(() => !!(initial || (index.value && data.value)));
const selected = computed(() => props.ammoId ? entries.value.find((item) => item.id === props.ammoId) : entries.value[0]);
const ammo = computed(() => data.value
  ? data.value.ammo.find((item) => item.id === selected.value?.id)
  : initial?.ammo?.id === selected.value?.id ? initial?.ammo : undefined);
const paired = computed(() => entries.value.find((item) => item.id === ammo.value?.paired));
const heading = ref<HTMLElement>();
const title = computed(() => selected.value?.name || (ready.value ? copy.missing : copy.title));
usePageHeader(title, heading);

async function load() {
  [index.value, data.value] = await Promise.all([
    loadJson<AmmoIndex>(indexPath, ssr),
    loadJson<AmmoData>(dataFile, ssr),
  ]);
}

onServerPrefetch(async () => {
  await load();
  setPreloadedSlice(preloadKey, {
    entries: entries.value, labels: index.value!.labels, aimRate: data.value!.aimRate, ammo: ammo.value,
  } satisfies PageData, ssr);
});

onMounted(() => {
  if (!index.value || !data.value) load().catch((reason) => { error.value = reason; });
});

const link = (ammoId: string) => ({ name: "bowgun_ammo", params: { locale, ammoId } });

useSeoMeta(() => {
  if (!ready.value) return {};
  if (!selected.value) return { title: documentTitle(locale, copy.missing), description: copy.missing, indexable: false };
  const { id, name } = selected.value;
  return {
    title: documentTitle(locale, name, copy.title),
    description: interpolate(copy.seoDescription, { name }),
    canonicalPath: router.resolve(link(id)).path,
    breadcrumbName: name,
    ogType: "article",
  };
});

const picker = ref<HTMLDetailsElement>();
const query = ref("");
const searchKey = (name: string) => name.replace(/\s+/g, "").toLowerCase();
const groups = computed(() => {
  const term = searchKey(query.value);
  return Object.entries(copy.groups).map(([key, label]) => ({
    label,
    items: entries.value.filter((item) => item.group === key && searchKey(item.name).includes(term)),
  })).filter((group) => group.items.length);
});

function closePicker() {
  if (!picker.value) return;
  picker.value.open = false;
  query.value = "";
  picker.value.querySelector("summary")?.focus({ preventScroll: true });
}
</script>

<template>
  <div class="page ammo">
    <div ref="heading" class="page-heading">
      <div>
        <p class="eyebrow">{{ copy.title }}</p>
        <h1>
          <AmmoLabel v-if="selected" :entry="selected" />
          <template v-else>{{ title }}</template>
        </h1>
      </div>
      <RouterLink v-if="paired" class="tonal-button" :to="link(paired.id)">
        <AmmoLabel :entry="paired" /> <Icon name="arrow" />
      </RouterLink>
    </div>
    <LoadState v-if="!ready || (selected && !ammo)" :error="error" />
    <section v-else-if="!selected" class="surface">
      <RouterLink v-if="entries.length" class="tonal-button" :to="link(entries[0].id)">{{ copy.back }}</RouterLink>
    </section>
    <template v-else-if="ammo && labels">
      <details ref="picker" class="surface picker" @keydown.esc="closePicker">
        <summary>
          <Icon name="tune" /> {{ copy.pick }}
          <span>{{ copy.groups[selected.group] }}</span>
          <strong><AmmoLabel :entry="selected" /></strong>
          <Icon name="chevronDown" class="chevron" />
        </summary>
        <SiteSearch v-model="query" small :label="copy.search" />
        <nav :aria-label="copy.pick">
          <div v-for="group in groups" :key="group.label" class="group">
            <h2>{{ group.label }}</h2>
            <div class="options">
              <RouterLink
                v-for="item in group.items" :key="item.id" :to="link(item.id)" class="chip"
                :aria-current="item.id === selected.id ? 'page' : undefined" @click="closePicker"
              >
                <AmmoLabel :entry="item" />
              </RouterLink>
            </div>
          </div>
          <p v-if="!groups.length">{{ copy.noResults }}</p>
        </nav>
      </details>
      <AmmoComparison
        :key="ammo.id" :ammo="ammo" :name="selected.name" :labels="labels"
        :aim-rate="data?.aimRate ?? initial!.aimRate"
      />
    </template>
  </div>
</template>

<style scoped>
.page-heading { flex-wrap: wrap; align-items: center; }
h1 { --ammo-icon-size: 1.1em; }
h1, summary strong { display: flex; align-items: center; gap: 8px; overflow-wrap: anywhere; }
.chip, .page-heading .tonal-button { max-width: 100%; white-space: normal; overflow-wrap: anywhere; }
section, .picker[open] { padding: 0 24px 24px; }
section { padding-top: 24px; }
.picker { padding: 0 24px; margin-bottom: 16px; }
summary {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 64px;
  padding-block: 12px;
  font-weight: 600;
  cursor: pointer;
  list-style: none;
}
summary::-webkit-details-marker { display: none; }
summary > span, .group h2 { font-size: 14px; color: var(--on-surface-variant); }
summary > span { margin-left: auto; font-weight: 400; }
summary strong, summary .icon { color: var(--primary); }
.chevron { transition: transform var(--dur-spring-fast) var(--spring); }
[open] .chevron { transform: rotate(180deg); }
nav { display: grid; gap: 16px; margin-top: 20px; }
.group { display: grid; grid-template-columns: 108px 1fr; gap: 8px; }
.group h2 { padding-top: 8px; }
.options { display: flex; flex-wrap: wrap; gap: 6px; }
@media (max-width: 650px) {
  .picker, .picker[open] { padding-inline: 16px; }
  summary { gap: 8px; font-size: 14px; }
  summary > span { display: none; }
  summary strong { margin-left: auto; text-align: end; }
  .group { display: block; }
  .group h2 { padding: 0 0 6px; }
}
@media (max-width: 420px) {
  summary { flex-wrap: wrap; }
  summary .chevron { margin-left: auto; }
  summary strong { order: 1; width: 100%; text-align: start; }
}
</style>
