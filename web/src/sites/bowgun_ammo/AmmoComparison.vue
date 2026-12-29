<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { GameIcon, SiteChip, SiteSelect } from "../../components";
import { formatNumber as fmt } from "../../composables/numbers";
import { interpolate, messages, useLocale } from "../../i18n";
import DistanceChart from "./DistanceChart.vue";
import { atDistance, skillRange } from "./range";
import { modes, weaponIcons, type Ammo, type Hit, type Mode, type Weapon } from "./types";

const props = defineProps<{ ammo: Ammo; labels: Record<string, string>; name: string; aimRate: number }>();
const text = messages(useLocale());
const copy = text.bowgun_ammo;
const columns = text.weapon_actions.columns;
const weapons: Weapon[] = ["heavy", "light"];
const level = ref(props.ammo.levels[0]);
const hits = computed(() => props.ammo.hits.filter((item) => item.level == null || item.level === level.value));
const hitIndex = ref(0);
const hit = computed(() => hits.value[hitIndex.value]);
const skill = ref(0);
const mode = ref<Mode>("motion");
const custom = ref(0);
const distance = ref(0);
const rawColumns = computed(() => {
  const keys = ["attack", "fixed", "element", "elementRate", "fixedStatus", "statusRate", "stun"] as const;
  return keys.filter((key) => key === "fixedStatus" ||
    hits.value.some((row) => key === "element" ? !!row.element : row[key] != null));
});
const rawLabels = { ...columns, element: copy.element };
function formatRaw(key: (typeof rawColumns.value)[number], row: Hit) {
  const value = row[key];
  if (value == null) return "—";
  if (typeof value === "object") return `${props.labels[`status_${value.type}`]} ${fmt(value.value)}`;
  return (key.endsWith("Rate") ? "×" : "") + fmt(value);
}
const availableGuns = computed(() => weapons.flatMap((key) => {
  const gun = hit.value?.[key];
  const name = props.labels[key];
  if (!gun || !name || (key === "light" && !props.ammo.lightLevels.includes(level.value))) return [];
  return [{ key, name, gun }];
}));
const modeOptions = computed(() => {
  const light = availableGuns.value.find(({ key }) => key === "light")?.gun;
  if (!light) return [];
  const rapid = props.ammo.rapidLevels.includes(level.value);
  return modes.filter((key) => {
    if (!props.labels[key] || light[key] == null) return false;
    if (key === "rapid") return rapid;
    if (key === "rapidLast") return rapid && light.rapid != null;
    return true;
  }).map((key) => ({ value: key, label: props.labels[key] }));
});
const customOptions = computed(() => (hit.value?.heavy?.custom ?? [])
  .map((_, value) => ({ value, label: props.labels[`custom${value}`] })).filter((item) => item.label));
const ranges = computed(() => availableGuns.value.flatMap(({ key, name, gun }) =>
  gun.range ? [{ key, name, range: gun.range }] : [],
));
const skillLevels = computed(() => {
  if (!ranges.value.length) return [];
  const count = Math.min(...ranges.value.map(({ range }) => range.skill.length));
  return Array.from({ length: count }, (_, level) => level);
});

watch(level, () => { hitIndex.value = 0; }, { flush: "sync" });
watch([modeOptions, customOptions], ([availableModes, availableCustoms]) => {
  if (!availableModes.some(({ value }) => value === mode.value)) mode.value = "motion";
  if (!availableCustoms.some(({ value }) => value === custom.value)) custom.value = 0;
});
watch(skillLevels, (levels) => {
  if (levels.length && !levels.includes(skill.value)) skill.value = 0;
});

const initialRange = ranges.value[0]?.range;
if (initialRange) distance.value = skillRange(initialRange, 0).start;

const cards = computed(() => {
  const row = hit.value;
  if (!row) return [];
  return availableGuns.value.map(({ key, name, gun }) => {
    const shot = key === "light" ? mode.value : "motion";
    const baseShot = shot === "rapidLast" ? "rapid" : shot;
    const factors: { label: string; value: number }[] = [
      { label: copy.level, value: gun.lv[level.value - 1] },
      { label: props.labels[baseShot], value: gun[baseShot]! },
    ];
    if (shot === "rapidLast") factors.push({ label: props.labels.rapidLast, value: gun.rapidLast! });
    if (gun.custom) factors.push({ label: props.labels[`custom${custom.value}`], value: gun.custom[custom.value] });
    const physical = factors.reduce((value, factor) => value * factor.value, row.attack);
    const range = gun.range && atDistance(gun.range, skill.value, distance.value);
    let attr = shot === "motion" ? gun.attr : gun[`${shot}Attr`];
    if (shot === "rapidLast" && attr != null) {
      attr = gun.rapidAttr == null ? undefined : gun.rapidAttr * attr;
    }
    return { key, title: name, factors, physical, range, attr };
  });
});
</script>

<template>
  <div class="comparison">
    <div class="settings surface">
      <div class="field" role="group" :aria-label="copy.level">
        <span>{{ copy.level }}</span>
        <div class="choices">
          <SiteChip v-for="lv in ammo.levels" :key="lv" :pressed="level === lv" @click="level = lv">
            Lv.{{ lv }}
          </SiteChip>
        </div>
      </div>
      <div v-if="hits.length > 1" class="field" role="group" :aria-label="copy.stage">
        <span>{{ copy.stage }}</span>
        <div class="choices">
          <SiteChip v-for="(row, i) in hits" :key="i" :pressed="hitIndex === i" @click="hitIndex = i">
            {{ i + 1 }} · {{ copy.stages[row.stage] }}
          </SiteChip>
        </div>
      </div>
      <div v-if="skillLevels.length && labels.ballistics" class="field" role="group" :aria-label="labels.ballistics">
        <span>{{ labels.ballistics }}</span>
        <div class="choices">
          <SiteChip v-for="lv in skillLevels" :key="lv" :pressed="skill === lv" @click="skill = lv">
            Lv.{{ lv }}
          </SiteChip>
        </div>
      </div>
      <p class="note">{{ copy.explain }}</p>
    </div>
    <template v-if="hit">
      <div v-if="cards.length" class="cards">
        <article v-for="card in cards" :key="card.key" class="surface">
          <header>
            <h2><GameIcon :name="weaponIcons[card.key]" /> {{ card.title }}</h2>
            <SiteSelect
              v-if="card.key === 'heavy' && customOptions.length" v-model="custom"
              :label="card.title" :options="customOptions"
            />
            <SiteSelect
              v-if="card.key === 'light' && modeOptions.length > 1" v-model="mode"
              :label="card.title" :options="modeOptions"
            />
          </header>
          <p v-if="card.key === 'light' && mode === 'rapidLast'" class="note">{{ copy.lastOnly }}</p>
          <div class="values">
            <div>
              <span>{{ card.range ? copy.best : copy.single }}</span>
              <strong v-if="!card.range">{{ fmt(card.physical) }}</strong>
              <strong v-else-if="card.range.best != null">{{ fmt(card.physical * card.range.best) }}</strong>
              <span v-else>{{ copy.outside }}</span>
            </div>
            <div v-if="card.range">
              <span>{{ interpolate(copy.current, { distance: fmt(distance) }) }}</span>
              <strong v-if="card.range.rate != null">{{ fmt(card.physical * card.range.rate) }}</strong>
              <b v-else>{{ copy.outside }}</b>
            </div>
          </div>
          <dl>
            <div><dt>{{ copy.base }}</dt><dd>{{ fmt(hit.attack) }}</dd></div>
            <div v-for="(factor, i) in card.factors" :key="i">
              <dt>{{ factor.label || copy.modifier }}</dt><dd>×{{ fmt(factor.value) }}</dd>
            </div>
            <div v-if="card.range">
              <dt>{{ copy.distanceRate }}</dt>
              <dd>
                {{ card.range.best == null ? "—" : "×" + fmt(card.range.best) }}
                / {{ card.range.rate == null ? "—" : "×" + fmt(card.range.rate) }}
              </dd>
            </div>
          </dl>
          <p class="formula">
            {{ fmt(hit.attack) }}<template v-for="(factor, i) in card.factors" :key="i"> × {{ fmt(factor.value) }}</template>
            = {{ fmt(card.physical) }}
          </p>
          <p v-if="card.range?.rate != null" class="formula">
            {{ fmt(card.physical) }} × {{ fmt(card.range.rate) }} = {{ fmt(card.physical * card.range.rate) }}
          </p>
          <dl v-if="card.attr != null || card.range" class="separate">
            <div v-if="card.attr != null">
              <dt><GameIcon v-if="hit.elementType" :name="hit.elementType" /> {{ copy.attr }}</dt>
              <dd>×{{ fmt(card.attr) }}</dd>
            </div>
            <div v-if="card.range">
              <dt>{{ copy.bonus }}</dt>
              <dd v-if="card.range.bonus != null">{{ card.range.bonus > 0 ? "+" : "" }}{{ fmt(card.range.bonus) }}</dd>
              <dd v-else>—</dd>
            </div>
          </dl>
        </article>
      </div>
      <DistanceChart
        v-if="ranges.length" v-model:distance="distance" :ranges="ranges" :aim-rate="aimRate"
        :name="name" :skill="skill" :skill-name="labels.ballistics"
      />
    </template>
    <section class="surface">
      <header><h2>{{ copy.stage }}</h2></header>
      <div v-if="hits.length" class="scroll" tabindex="0" role="region" :aria-label="copy.stage">
        <table class="data-table">
          <thead>
            <tr>
              <th scope="col">{{ text.weapon_actions.request }}</th>
              <th v-for="key in rawColumns" :key="key" scope="col">{{ rawLabels[key] }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, i) in hits" :key="i" :class="{ active: hitIndex === i }">
              <th scope="row">
                <SiteChip small :pressed="hitIndex === i" @click="hitIndex = i">
                  {{ i + 1 }} · {{ copy.stages[row.stage] }}
                </SiteChip>
                <span class="mono">{{ row.request }}</span>
              </th>
              <td v-for="key in rawColumns" :key="key">
                <GameIcon v-if="key === 'element' && row.elementType" :name="row.elementType" />
                <GameIcon v-if="key === 'fixedStatus' && row.fixedStatus" :name="row.fixedStatus.type" />
                {{ formatRaw(key, row) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!cards.length" class="note">{{ hit ? copy.rawOnly : copy.noHits }}</p>
    </section>
  </div>
</template>

<style scoped>
.comparison { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); font-variant-numeric: tabular-nums; }
.surface { padding: 22px 24px; min-width: 0; }
.settings, header, .choices { display: flex; align-items: center; flex-wrap: wrap; }
.settings { gap: 18px 32px; }
.settings .note { flex-basis: 100%; margin: 0; }
.field { display: grid; gap: 8px; }
.field > span, .values span, .note, dt { color: var(--on-surface-variant); font-size: 14px; }
.choices { gap: 6px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 400px), 1fr)); gap: 16px; }
header { justify-content: space-between; gap: 8px; min-height: 40px; }
h2 { font-size: 20px; }
.values { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 4px; margin: 16px 0; }
.values div { padding: 12px 16px; border-radius: var(--shape-l) 4px 4px var(--shape-l); background: var(--surface-high); }
.values div:only-child { border-radius: var(--shape-l); }
.values div + div { border-radius: 4px var(--shape-l) var(--shape-l) 4px; background: var(--primary-container); color: var(--on-primary-container); }
.values div + div span { color: inherit; }
.values strong { display: block; font-size: clamp(24px, 3vw, 32px); line-height: 1.4; overflow-wrap: anywhere; }
.values b { display: block; line-height: 2.2; }
dl { display: grid; gap: 6px; margin: 14px 0; }
dl div { display: flex; justify-content: space-between; gap: 12px; align-items: baseline; }
dd { margin: 0; color: var(--primary); font-weight: 650; white-space: nowrap; }
.separate { border-top: 1px solid var(--divider); padding-top: 12px; margin-bottom: 0; }
.formula { font: 14px/1.7 var(--mono); overflow-wrap: anywhere; }
.note { margin-top: 12px; }
.scroll { overflow: auto; margin-top: 12px; border-radius: var(--shape-m); }
th, td { padding: 10px 14px; text-align: right; white-space: nowrap; }
th:first-child { text-align: left; }
.mono { margin-left: 10px; font-size: 13px; font-weight: 400; }
.active { background: color-mix(in srgb, var(--primary-container) 40%, transparent); }
@media (max-width: 650px) {
  .surface { padding: 16px; }
  .choices button { padding-inline: 11px; }
  .values div { padding: 10px; }
  .values span { font-size: 13px; }
  .settings { gap: 16px; }
  th, td { padding: 8px 10px; }
  thead th { white-space: normal; }
}
</style>
