<script setup lang="ts">
import { computed, onMounted, onServerPrefetch, ref, shallowRef } from "vue";
import { useRouter } from "vue-router";
import { GameIcon, Icon, LoadState, SiteButton, SiteSearch } from "../../components";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { formatNumber } from "../../composables/numbers";
import { usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { LOCALES, dataPath, documentTitle, interpolate, messages, useLocale } from "../../i18n";

const columns = [
  "attack", "fixedElement", "fixed", "stun", "breakRate", "elementRate", "fixedStatus", "statusRate",
  "_IsBoostAttack", "_BoostAddDamageRate", "_BoostGaugeAddRate",
] as const;

interface FixedValue {
  type: string;
  name: string;
  value: number;
}
interface Hit {
  request: number;
  condition: string | null;
  attack: number;
  _IsBoostAttack: boolean;
  _BoostAddDamageRate: number;
  _BoostGaugeAddRate: number;
  fixedElement: FixedValue | null;
  fixed: number;
  stun: number | null;
  breakRate: number | null;
  elementRate: number | null;
  fixedStatus?: FixedValue;
  statusRate: number | null;
}
const boostColumns = ["condition", "subject", "move", "level", "channel", "operation", "value", "ordinary", "duration", "note"] as const;
type BoostColumn = (typeof boostColumns)[number];
interface WeaponSheet {
  boostLabels: Record<BoostColumn | "title", string>;
  boostModifiers: Record<BoostColumn, string | number | null>[];
  id: string;
  name: string;
  groups: { name: string; internal: string | null; rows: Hit[] }[];
}
interface WeaponTab {
  id: string;
  name: string;
}
interface WeaponPreload {
  tabs: WeaponTab[];
  sheet: WeaponSheet | null;
}

const props = withDefaults(defineProps<{ weaponId?: string }>(), { weaponId: "" });
const router = useRouter();
const locale = useLocale();
const copy = messages(locale).weapon_actions;
const formatCount = new Intl.NumberFormat(LOCALES[locale].tag);
const actionsPath = dataPath(locale, "weapon_actions/actions.json");
const ssr = useSsrDataContext();
const preloadKey = computed(() => `weapons:${locale}:page:${props.weaponId}`);

const fullSheets = shallowRef<WeaponSheet[] | null>(
  getCachedJson<WeaponSheet[]>(actionsPath) ?? null,
);
const preloaded = shallowRef<WeaponPreload | null>(
  fullSheets.value ? null : getPreloadedSlice<WeaponPreload>(preloadKey.value, ssr) ?? null,
);
const error = shallowRef<Error | null>(null);
const query = ref("");
const heading = ref<HTMLElement | null>(null);

const tabs = computed<WeaponTab[]>(() =>
  fullSheets.value
    ? fullSheets.value.map((s) => ({ id: s.id, name: s.name }))
    : preloaded.value?.tabs ?? [],
);
const targetId = computed(() => props.weaponId || tabs.value[0]?.id);
const sheet = computed<WeaponSheet | null>(() => {
  if (fullSheets.value) {
    return fullSheets.value.find((item) => item.id === targetId.value) ?? null;
  }
  return preloaded.value?.sheet ?? null;
});
const ready = computed(() => Boolean(fullSheets.value || preloaded.value));
const pageHeading = computed(() => (sheet.value ? interpolate(copy.heading, { weapon: sheet.value.name }) : copy.title));
usePageHeader(pageHeading, heading);

onServerPrefetch(async () => {
  const all = await loadJson<WeaponSheet[]>(actionsPath, ssr);
  const id = props.weaponId || all[0]?.id;
  const payload: WeaponPreload = {
    tabs: all.map((s) => ({ id: s.id, name: s.name })),
    sheet: all.find((s) => s.id === id) ?? null,
  };
  setPreloadedSlice(preloadKey.value, payload, ssr);
  preloaded.value = payload;
});

onMounted(() => {
  if (!fullSheets.value) {
    loadJson<WeaponSheet[]>(actionsPath).then(
      (data) => {
        fullSheets.value = data;
      },
      (failure: unknown) => {
        if (!preloaded.value) {
          error.value = failure instanceof Error ? failure : new Error(String(failure));
        }
      },
    );
  }
});

useSeoMeta(() => {
  if (!ready.value) return {};
  if (!props.weaponId) {
    if (!sheet.value) return { indexable: false };
    return {
      description: copy.description,
      canonicalPath: router.resolve({ name: "weapon_actions", params: { locale, weaponId: sheet.value.id } }).path,
      breadcrumbName: sheet.value.name,
    };
  }
  if (!sheet.value) {
    return {
      title: documentTitle(locale, copy.missingTitle),
      description: interpolate(copy.missingWeapon, { id: props.weaponId }),
      indexable: false,
    };
  }
  const hitCount = sheet.value.groups.reduce((sum, group) => sum + group.rows.length, 0);
  return {
    title: documentTitle(locale, interpolate(copy.seoTitle, { weapon: sheet.value.name })),
    description: interpolate(copy.seoDescription, {
      weapon: sheet.value.name,
      groups: formatCount.format(sheet.value.groups.length),
      hits: formatCount.format(hitCount),
    }),
    ogType: "article",
    breadcrumbName: sheet.value.name,
  };
});

const groups = computed(() => {
  const text = query.value.trim().toLowerCase();
  return (sheet.value?.groups ?? []).filter((group) =>
    !text || group.name.toLowerCase().includes(text) || group.internal?.toLowerCase().includes(text),
  );
});
const count = computed(() => groups.value.reduce((sum, group) => sum + group.rows.length, 0));
function closeWeaponPicker(event: MouseEvent) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const picker = (event.currentTarget as HTMLAnchorElement).closest("details");
  if (!picker) return;
  picker.open = false;
  picker.querySelector("summary")?.focus({ preventScroll: true });
}

function conditionPreview(condition: string) {
  return `${condition.slice(0, 32).trimEnd()}…`;
}

function format(column: (typeof columns)[number], row: Hit) {
  if (column === "_IsBoostAttack") return row._IsBoostAttack ? "✓" : "—";
  const value = row[column];
  if (value == null) return "—";
  if (typeof value === "object") return `${value.name} ${formatNumber(value.value)}`;
  const text = formatNumber(value);
  return column.endsWith("Rate") ? `×${text}` : text;
}
</script>

<template>
  <div class="page weapons-page">
    <div ref="heading" class="page-heading">
      <div>
        <p class="eyebrow">{{ copy.title }}</p>
        <h1>{{ pageHeading }}</h1>
      </div>
    </div>
    <LoadState v-if="!ready" :error="error" />
    <section v-else-if="!sheet" class="surface no-weapon">
      <p>{{ interpolate(copy.missingWeapon, { id: props.weaponId }) }}</p>
      <RouterLink class="tonal-button" :to="{ name: 'weapon_actions', params: { weaponId: tabs[0]?.id ?? '' } }">{{ copy.back }}</RouterLink>
    </section>
    <section v-else class="surface weapon-sheet">
      <component
        v-for="layout in ['tabs', 'picker']"
        :is="layout === 'picker' ? 'details' : 'div'"
        :key="layout"
        :class="`weapon-${layout}`"
      >
        <summary v-if="layout === 'picker'" class="weapon-picker-trigger">
          <span>{{ copy.weaponTypes }}</span>
          <strong><GameIcon :name="sheet.id" />{{ sheet.name }}</strong>
          <Icon name="chevronDown" />
        </summary>
        <nav class="weapons" :aria-label="copy.weaponTypes">
          <RouterLink
            v-for="item in tabs"
            :key="item.id"
            :to="{ name: 'weapon_actions', params: { weaponId: item.id } }"
            class="chip"
            :aria-current="item.id === sheet.id ? 'page' : undefined"
            @click="closeWeaponPicker"
          >
            <GameIcon :name="item.id" />
            <span>{{ item.name }}</span>
          </RouterLink>
        </nav>
      </component>
      <details v-if="sheet.boostModifiers.length" class="boost-section">
        <summary>{{ sheet.boostLabels.title }}</summary>
        <div class="table-scroll" tabindex="0" role="region" :aria-label="sheet.boostLabels.title">
          <table class="data-table">
            <thead><tr><th v-for="key in boostColumns" :key="key" scope="col">{{ sheet.boostLabels[key] }}</th></tr></thead>
            <tbody><tr v-for="(modifier, index) in sheet.boostModifiers" :key="index">
              <td v-for="key in boostColumns" :key="key" :class="{ condition: key === 'note' }">{{ typeof modifier[key] === 'number' ? formatNumber(Number(modifier[key])) : modifier[key] || '—' }}</td>
            </tr></tbody>
          </table>
        </div>
      </details>
      <header class="table-bar">
        <div class="table-title">
          <h2><GameIcon :name="sheet.id" />{{ sheet.name }}</h2>
          <output class="count-label">{{ interpolate(count === 1 ? copy.singleHit : copy.count, { hits: formatCount.format(count) }) }}</output>
        </div>
        <SiteSearch v-model="query" small :label="copy.search" />
      </header>
      <div v-if="count" :key="sheet.id" class="table-scroll action-scroll" role="region" tabindex="0" :aria-label="pageHeading">
        <table class="data-table action-table">
          <thead>
            <tr>
              <th scope="col" class="hit-heading">
                {{ copy.move }} · <span>{{ copy.request }}</span> · <span>{{ copy.condition }}</span>
              </th>
              <th v-for="key in columns" :key="key" scope="col" :class="key">{{ copy.columns[key] }}</th>
            </tr>
          </thead>
          <tbody v-for="(group, index) in groups" :key="`${index}:${query}`">
            <tr class="move-heading">
              <th scope="rowgroup" :colspan="columns.length + 1" :title="group.internal || undefined">
                <span>{{ group.name }}</span>
              </th>
            </tr>
            <tr v-for="(row, i) in group.rows" :key="i">
              <th scope="row" class="hit-heading">
                <span class="record-id">#{{ row.request }}</span>
                <details v-if="row.condition && row.condition.length > 60" class="condition">
                  <summary :aria-label="`${conditionPreview(row.condition)} · ${copy.condition} · ${copy.move} ${index + 1} · ${group.name} #${row.request} (${i + 1}/${group.rows.length})`">
                    <span class="preview">{{ conditionPreview(row.condition) }}</span>
                    <span class="expanded">{{ copy.condition }}</span>
                    <Icon name="chevronDown" />
                  </summary>
                  {{ row.condition }}
                </details>
                <span v-else-if="row.condition" class="condition">{{ row.condition }}</span>
              </th>
              <td
                v-for="key in columns"
                :key="key"
                :class="{ power: key === 'attack' }"
                :aria-label="row[key] == null ? copy.noValue : undefined"
              >
                <GameIcon v-if="key === 'fixedElement' && row.fixedElement" :name="row.fixedElement.type" class="hit-icon" />
                <GameIcon v-else-if="key === 'fixedStatus' && row.fixedStatus" :name="row.fixedStatus.type" class="hit-icon" />
                {{ format(key, row) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="no-results">{{ copy.empty }} <SiteButton variant="text" @click="query = ''">{{ copy.clear }}</SiteButton></p>
    </section>
  </div>
</template>

<style scoped>
.boost-section summary { cursor: pointer; padding: 16px 24px; color: var(--primary); font-weight: 650; }
.weapon-sheet { overflow: hidden; }
.no-weapon { padding: 32px 24px; display: flex; flex-direction: column; align-items: flex-start; gap: 16px; }
.weapons { display: flex; flex-wrap: wrap; gap: 8px; padding: 20px 24px; border-bottom: 1px solid var(--divider); }
.weapon-picker { display: none; }
.table-bar, .table-title { display: flex; align-items: center; gap: 14px; }
.table-bar { justify-content: space-between; padding: 16px 24px; }
.table-title h2, .weapon-picker-trigger strong { display: flex; align-items: center; gap: 8px; }
.table-title h2 { font-size: 21px; }
.table-bar .search-field { max-width: 240px; }
.table-scroll { overflow: auto; max-height: 70vh; scrollbar-gutter: stable; }
.boost-section table { min-width: 64rem; white-space: nowrap; }
.boost-section :is(th, td) { padding: 9px 12px; text-align: right; }
.boost-section thead th { position: sticky; top: 0; z-index: 2; }
.boost-section thead th:first-child { text-align: left; padding-left: 24px; }
.boost-section td { font-family: var(--mono); font-size: 13px; }
.boost-section td.condition {
  width: 18%;
  min-width: 10rem;
  text-align: left;
  white-space: normal;
  overflow-wrap: anywhere;
  color: var(--on-surface-variant);
  font-family: var(--font);
}
.action-table {
  --hit-width: min(30vw, 23rem);
  --head-height: 3.75rem;
  min-width: calc(var(--hit-width) + 81rem);
  table-layout: fixed;
  overflow-wrap: anywhere;
}
.action-table :is(th, td) { padding: 9px 12px; text-align: right; }
.action-table thead th {
  position: sticky;
  top: 0;
  z-index: 3;
  height: var(--head-height);
  font-size: 14px;
  line-height: 1.35;
}
.action-table .hit-heading {
  position: sticky;
  left: 0;
  z-index: 1;
  width: var(--hit-width);
  text-align: left;
  padding-left: 20px;
  border-right: 1px solid var(--divider);
}
.action-table thead .hit-heading { z-index: 4; }
.action-table thead .fixedElement { width: 9rem; }
.action-table thead .fixedStatus { width: 11rem; }
.hit-icon { margin-inline-end: 4px; }
.action-table thead :is(._BoostAddDamageRate, ._BoostGaugeAddRate) { width: 9rem; }
.hit-heading > span:not(.condition) { white-space: nowrap; }
.action-table tbody { clip-path: inset(0); }
.action-table tbody .hit-heading { background: var(--surface); font-weight: 400; }
.action-table .move-heading { position: sticky; top: var(--head-height); z-index: 2; }
.action-table .move-heading th { padding: 0; text-align: left; background: var(--secondary-container); color: var(--on-secondary-container); }
.move-heading span {
  display: inline-block;
  position: sticky;
  left: 0;
  max-width: calc(100vw - 5rem);
  padding: 7px 20px;
  font-weight: 700;
}
.record-id { margin-right: 8px; color: var(--primary); font: 700 13px var(--mono); }
.hit-heading .condition { color: var(--on-surface-variant); font-size: 14px; }
details.condition { display: inline; }
.condition summary {
  display: inline;
  list-style: none;
  cursor: pointer;
  /* Leave room for both the column headings and a wrapped move name. */
  scroll-margin-top: calc(var(--head-height) + 6rem);
}
.condition summary::-webkit-details-marker { display: none; }
.condition summary:focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; }
.condition .icon { width: 18px; height: 18px; vertical-align: middle; color: var(--primary); }
.condition:not([open]) .expanded, .condition[open] .preview { display: none; }
.condition[open] summary { display: block; font-weight: 600; }
.condition[open] .icon { transform: rotate(180deg); }
@media (hover: hover) {
  .boost-section tbody { transition: background-color var(--dur-effects-fast) var(--effects); }
  .boost-section tbody:hover { background: var(--surface-hover); }
  .action-table tbody tr:hover, .action-table tbody tr:hover .hit-heading { background: var(--surface-hover); }
}
.action-table td { white-space: nowrap; font-family: var(--mono); font-size: 13px; }
.power { font-weight: 750; color: var(--primary); }
.no-results { padding: 28px 24px; }
@media (max-width: 650px) {
  .weapon-tabs { display: none; }
  .weapon-picker {
    display: block;
    padding: 14px;
    border-bottom: 1px solid var(--divider);
  }
  .weapon-picker-trigger {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    min-height: 48px;
    padding: 6px 12px;
    border-radius: var(--shape-m);
    background: var(--secondary-container);
    color: var(--on-secondary-container);
    line-height: 1.3;
    list-style: none;
    cursor: pointer;
  }
  .weapon-picker-trigger::-webkit-details-marker { display: none; }
  .weapon-picker-trigger > span { grid-column: 1; font-size: 12px; }
  .weapon-picker-trigger strong { grid-column: 1; font-weight: 650; }
  .weapon-picker-trigger .icon { grid-column: 2; grid-row: 1 / span 2; }
  .weapon-picker[open] .weapon-picker-trigger .icon { transform: rotate(180deg); }
  .weapons {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
    padding: 10px 0 0;
    border-bottom: 0;
  }
  .weapons .chip { min-height: 44px; padding-inline: 8px; text-align: center; overflow-wrap: anywhere; }
  .table-bar { padding: 14px; align-items: start; flex-wrap: wrap; }
  .table-title { flex-wrap: wrap; gap: 8px; }
  .table-bar .search-field { max-width: none; flex: 1 1 160px; }
  .boost-section :is(th, td) { padding: 8px 10px; }
  .boost-section thead th { white-space: normal; }
  .boost-section thead th:first-child { padding-left: 14px; }
  .action-scroll { container-type: inline-size; }
  .action-table { --hit-width: min(47vw, calc(100cqi - 11rem)); --head-height: 4rem; min-width: calc(var(--hit-width) + 77rem); }
  .action-table :is(th, td), .action-table .hit-heading { padding: 8px 10px; }
  .action-table thead th { font-size: 13px; }
  .action-table thead .attack { width: 5.5rem; }
  .action-table thead :is(._BoostAddDamageRate, ._BoostGaugeAddRate) { width: 7.75rem; }
  .move-heading span { padding: 7px 10px; }
  .hit-heading .condition { font-size: 13px; }
}
@media (max-width: 360px) {
  .action-table { --head-height: 4.5rem; }
}
</style>
