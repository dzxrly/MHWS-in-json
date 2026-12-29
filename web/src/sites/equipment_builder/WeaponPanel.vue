<script setup lang="ts">
import { computed } from "vue";
import { GameIcon, SiteSelect } from "../../components";
import { useCatalog, weaponIcons } from "./catalog";
import SkillEditor from "./SkillEditor.vue";
import SlotEditor from "./SlotEditor.vue";
import type { WeaponChoice } from "./profile";

const w = defineModel<WeaponChoice>({ required: true });
const { data, c, labels, name, weapons, skillText, slotsText } = useCatalog();
const options = computed(() => [
  { value: "custom", label: c.custom },
  ...data.weapons.filter(piece => piece.type === w.value.type && (!piece.artian ||
    (weapon.value?.artian ? piece.id === w.value.id :
      piece === data.weapons.find(other => other.type === piece.type && other.artian))))
    .map(piece => ({ value: piece.id, label: name(piece.id) + " · R" + piece.rare })),
]);
const weapon = computed(() => weapons.get(w.value.id));

function artianOptions(ids: string[]) {
  return [{ value: "", label: c.unset }, ...[...new Set(ids)].map(value => ({ value, label: name(value) }))];
}
const series = artianOptions(data.artian.map(([id]) => id));
const groups = computed(() => artianOptions(data.artian.filter(([s]) =>
  !w.value.series || w.value.series === s).map(([, id]) => id)));
// A weapon can contribute fewer pieces than the first set bonus requires.
const skillLevels = new Map(data.skills.map(({ id, levels }) =>
  [id, Array.from({ length: Math.max(...levels) }, (_, i) => i + 1)]));

function chooseSeries(series: string) {
  if (w.value.series !== series) Object.assign(w.value, { series, group: "" });
}

function choose(id: string) {
  Object.assign(w.value, { id, series: "", group: "" });
}
</script>

<template>
  <h2>{{ c.weapon }}</h2>
  <div class="eb-fields">
    <label>{{ c.weaponType }}
      <SiteSelect :model-value="w.type" searchable :label="c.weaponType"
        :options="Object.entries(labels.weaponTypes).map(([value, label]) => ({ value, label }))"
        @update:model-value="w.type = $event; choose('custom')">
        <template #prefix="{ value }"><GameIcon :name="weaponIcons[value]" /></template>
      </SiteSelect>
    </label>
    <label>{{ c.weapon }}
      <SiteSelect :model-value="w.id" searchable :options="options" :label="c.weapon" @update:model-value="choose" />
    </label>
  </div>
  <template v-if="weapon">
    <p>{{ [slotsText(weapon.slots), skillText(weapon.skills), weapon.defense && c.defense + ' +' + weapon.defense].filter(Boolean).join(' / ') || '—' }}</p>
    <div v-if="weapon.artian" class="eb-fields">
      <label>{{ c.SERIES }}
        <SiteSelect :model-value="w.series" searchable :options="series" :label="c.SERIES" @update:model-value="chooseSeries" />
      </label>
      <label>{{ c.GROUP }}
        <SiteSelect v-model="w.group" searchable :options="groups" :label="c.GROUP" />
      </label>
    </div>
  </template>
  <template v-else>
    <SlotEditor v-model="w.custom.slots" weapon-only />
    <SkillEditor v-model="w.custom.skills" :levels="skillLevels" />
  </template>
</template>

<style scoped>
.game-icon { margin-inline-end: 6px; }
</style>
