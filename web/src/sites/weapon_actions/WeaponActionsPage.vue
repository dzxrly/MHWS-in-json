<script setup lang="ts">
import { computed, onMounted, onServerPrefetch, ref, shallowRef } from "vue";
import { useRouter } from "vue-router";
import Icon from "../../components/Icon.vue";
import LoadState from "../../components/LoadState.vue";
import { getCachedJson, getPreloadedSlice, loadJson, setPreloadedSlice, useSsrDataContext } from "../../composables/data";
import { formatNumber } from "../../composables/numbers";
import { usePageHeader } from "../../composables/page_header";
import { useSeoMeta } from "../../composables/seo";
import { LOCALES, dataPath, documentTitle, interpolate, messages, useLocale } from "../../i18n";

const columns = [
  "attack", "fixedElement", "fixed", "stun", "breakRate", "elementRate", "statusRate", "_IsBoostAttack", "_BoostAddDamageRate", "_BoostGaugeAddRate",
] as const;

interface Hit {
  request: number;
  condition: string | null;
  attack: number;
  _IsBoostAttack: boolean;
  _BoostAddDamageRate: number;
  _BoostGaugeAddRate: number;
  fixedElement: { name: string; value: number } | null;
  fixed: number;
  stun: number | null;
  breakRate: number | null;
  elementRate: number | null;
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

function format(column: (typeof columns)[number], row: Hit) {
  if (column === "_IsBoostAttack") return row._IsBoostAttack ? "✓" : "—";
  if (column === "fixedElement") {
    const element = row.fixedElement;
    return element ? `${element.name} ${formatNumber(element.value)}` : "—";
  }
  const value = row[column];
  if (value == null) return "—";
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
          <strong>{{ sheet.name }}</strong>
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
            {{ item.name }}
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
        <div class="table-title"><h2>{{ sheet.name }}</h2><output class="count-label">{{ interpolate(count === 1 ? copy.singleHit : copy.count, { hits: formatCount.format(count) }) }}</output></div>
        <label class="search-field small">
          <Icon name="search" /><input v-model="query" type="search" :placeholder="copy.search" :aria-label="copy.search" />
        </label>
      </header>
      <div v-if="count" class="table-scroll" role="region" tabindex="0" :aria-label="pageHeading">
        <table class="data-table">
          <thead>
            <tr>
              <th scope="col">{{ copy.move }}</th>
              <th scope="col">{{ copy.request }}</th>
              <th v-for="key in columns" :key="key" scope="col">{{ copy.columns[key] }}</th>
              <th scope="col" class="condition">{{ copy.condition }}</th>
            </tr>
          </thead>
          <tbody v-for="(group, index) in groups" :key="index">
            <tr v-for="(row, i) in group.rows" :key="i">
              <th v-if="i === 0" scope="rowgroup" :rowspan="group.rows.length" class="action-name" :title="group.internal || undefined">{{ group.name }}</th>
              <td class="record-id">{{ row.request }}</td>
              <td
                v-for="key in columns"
                :key="key"
                :class="{ power: key === 'attack' }"
                :aria-label="row[key] == null ? copy.noValue : undefined"
              >{{ format(key, row) }}</td>
              <td class="condition" :aria-label="row.condition ? undefined : copy.noCondition">{{ row.condition || "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="no-results">{{ copy.empty }} <button type="button" class="text-button" @click="query = ''">{{ copy.clear }}</button></p>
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
.table-title h2 { font-size: 21px; }
.table-bar .search-field { max-width: 240px; }
.table-scroll { overflow: auto; max-height: 70vh; scrollbar-gutter: stable; }
table { min-width: 64rem; white-space: nowrap; font-variant-numeric: tabular-nums; }
th, td { padding: 9px 12px; text-align: right; }
thead th { position: sticky; top: 0; z-index: 2; }
thead th:first-child, .action-name { text-align: left; padding-left: 24px; }
.action-name, td.condition { white-space: normal; overflow-wrap: anywhere; }
.action-name { width: 21%; min-width: 12rem; font-weight: 650; vertical-align: top; }
.condition { width: 18%; min-width: 10rem; text-align: left; }
td.condition { color: var(--on-surface-variant); font-family: var(--font); }
tbody + tbody tr:first-child > * { border-top: 1px solid var(--divider); }
@media (hover: hover) {
  tbody { transition: background-color var(--dur-effects-fast) var(--effects); }
  tbody:hover { background: var(--surface-hover); }
}
td { font-family: var(--mono); font-size: 13px; }
.power { font-weight: 750; color: var(--primary); }
.record-id { color: var(--on-surface-variant); }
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
  .weapon-picker-trigger span { grid-column: 1; font-size: 12px; }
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
  .weapons .chip { min-height: 44px; padding-inline: 8px; text-align: center; }
  .table-bar { padding: 14px; align-items: start; flex-wrap: wrap; }
  .table-title { flex-wrap: wrap; gap: 8px; }
  .table-bar .search-field { max-width: none; flex: 1 1 160px; }
  th, td { padding: 8px 10px; }
  thead th { white-space: normal; }
  thead th:first-child, .action-name { padding-left: 14px; }
  .action-name { width: 10rem; min-width: 10rem; }
}
</style>
