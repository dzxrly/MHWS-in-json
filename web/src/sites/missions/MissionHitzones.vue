<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { GameIcon, LoadState, SiteChip, SiteControlGroup, SiteSelect, SiteSwitch } from "../../components";
import { translator, useLocale } from "../../i18n";
import { number } from "./format";
import type { HitzoneRow, MissionHitzoneData } from "./hitzones";

const props = defineProps<{
  hitzoneId: string;
  data?: MissionHitzoneData;
  error: Error | null;
}>();
const t = translator(useLocale(), "missions");
const columns = [
  ["hitSever", "Wp00"], ["hitBlunt", "Wp04"], ["hitShot", "Wp12"],
  ["hitFire", "FIRE"], ["hitWater", "WATER"], ["hitThunder", "ELEC"],
  ["hitIce", "ICE"], ["hitDragon", "DRAGON"], ["hitStun", "STUN"],
] as const;
const kindLabels = {
  part: "hitParts", break: "hitBreaks", state: "hitStates", scar: "hitWounds", weak: "hitWeakPoints",
} as const;
const profile = computed(() => props.data?.profiles[props.hitzoneId]);
const rows = computed(() => profile.value?.rows ?? []);
const kinds = computed(() => [...new Set(rows.value.map(row => row.kind))]);
const selected = ref<HitzoneRow["kind"] | null>(null);
const categoryRows = computed(() => selected.value ? rows.value.filter(row => row.kind === selected.value) : rows.value);
const selectedState = ref<string | null>(null);
const states = computed(() => [...new Set(categoryRows.value.map(row => row.state))]);
const stateOptions = computed(() => {
  const text = props.data?.text.states;
  if (!text) return [];
  return [
    { value: null, label: t("hitAllStates") },
    ...states.value.map(value => ({ value, label: text[value] })),
  ];
});
const visibleRows = computed(() => selectedState.value === null
  ? categoryRows.value
  : categoryRows.value.filter(row => row.state === selectedState.value));

watch(() => props.hitzoneId, () => { selected.value = null; });
watch([selected, () => props.hitzoneId], () => { selectedState.value = null; });

const compare = ref(true);
const hasChanges = computed(() => rows.value.some(row =>
  row.baseline?.some((value, i) => value !== row.values[i]),
));

function changed(row: HitzoneRow, index: number) {
  return compare.value && row.baseline && row.baseline[index] !== row.values[index];
}
</script>

<template>
  <section class="mission-hitzones" :aria-label="t('hitzones')">
    <div class="hitzone-heading">
      <h4>{{ t("hitzones") }}</h4>
      <SiteSwitch v-if="hasChanges" v-model="compare">{{ t("compareHitzones") }}</SiteSwitch>
    </div>
    <template v-if="data && profile">
      <p v-if="profile.note" class="hitzone-note">{{ data.text.notes[profile.note] }}</p>
      <SiteControlGroup v-if="kinds.length > 1 || states.length > 1" class="hitzone-filters"
        role="group" :aria-label="t('hitzones')">
        <template v-if="kinds.length > 1">
          <SiteChip small :pressed="!selected" @click="selected = null">{{ t("hitAll") }}</SiteChip>
          <SiteChip v-for="kind in kinds" :key="kind" small :pressed="selected === kind"
            @click="selected = kind">{{ t(kindLabels[kind]) }}</SiteChip>
        </template>
        <SiteSelect v-if="states.length > 1" v-model="selectedState" :label="t('hitStateFilter')"
          :options="stateOptions" :searchable="states.length > 8" />
      </SiteControlGroup>
      <div class="mission-table-scroll" tabindex="0" role="region" :aria-label="t('hitzones')">
        <table class="data-table mission-table hitzone-table" :aria-label="t('hitzones')">
          <thead><tr>
            <th scope="col">{{ t("hitPartState") }}</th>
            <th v-for="[column, icon] in columns" :key="column" scope="col" :title="t(column)">
              <GameIcon :name="icon" />{{ t(column) }}
            </th>
          </tr></thead>
          <tbody>
            <tr v-for="(row, index) in visibleRows" :key="index">
              <th scope="row">
                {{ data.text.parts[row.part] }}
                <small>{{ data.text.states[row.state] }}</small>
              </th>
              <td v-for="(value, i) in row.values" :key="i" :class="{ changed: changed(row, i) }">
                <small v-if="row.baseline && changed(row, i)">{{ number(row.baseline[i]) }} → </small>{{ number(value) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
    <LoadState v-else :error="error" />
  </section>
</template>

<style scoped>
.mission-hitzones { margin-top: 20px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
.hitzone-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.hitzone-heading h4 { font-size: 15px; }
.hitzone-filters { --control-height: 32px; }
.hitzone-note {
  padding: 10px 14px;
  border-radius: var(--shape-m);
  background: var(--tertiary-container);
  color: var(--on-tertiary-container);
  font-size: 14px;
  white-space: pre-line;
}
.hitzone-table th:first-child {
  position: sticky;
  left: 0;
  min-width: 7rem;
  width: clamp(7rem, 32vw, 13rem);
  max-width: clamp(7rem, 32vw, 13rem);
  overflow-wrap: anywhere;
  box-shadow: 1px 0 var(--divider);
}
.hitzone-table tbody th { background: var(--surface); font-weight: 600; }
.hitzone-table th small { display: block; color: var(--on-surface-variant); font-size: 12px; font-weight: 400; }
.hitzone-table .game-icon { display: block; margin: 0 auto 2px; --game-icon-size: 24px; }
.hitzone-table :is(th, td):not(:first-child) { min-width: 3rem; white-space: nowrap; text-align: center; }
.hitzone-table :is(th, td):is(:nth-child(5), :last-child) { border-left: 1px solid var(--divider); }
.hitzone-table tbody tr:hover > :is(th, td:not(.changed)) { background: var(--surface-hover); }
.hitzone-table td.changed { background: var(--primary-container); color: var(--on-primary-container); font-weight: 700; }
.hitzone-table td small { font-weight: 400; font-size: 12px; }
</style>
