<script setup lang="ts">
import { computed, ref } from "vue";
import { GameIcon, SiteChip, SiteControlGroup, SiteSearch, SiteSelect } from "../../components";
import { contains, elements, engines, parts, useCatalog } from "./catalog";
import SlotEditor from "./SlotEditor.vue";
import { armorSlots, defaultLimit, type Conditions } from "./profile";
import type { Part } from "./types";

const q = defineModel<Conditions>({ required: true });
const cat = useCatalog();
const { data, c, name, skillText, slotsText, armor } = cat;
const part = ref<Part | "fixed">("HELM");
const filter = ref("");
const pieces = computed(() => (part.value === "fixed" ? data.charms : data.armor.filter(a => a.part === part.value))
  .filter(p => contains(name(p.id) + " " + skillText(p.skills), filter.value)));
const rareOptions = Array.from({ length: cat.maxRare - cat.minRare + 1 }, (_, i) => i + cat.minRare);
const locked = computed(() => Object.values(q.value.locks));
function toggleLock(id: string) {
  const key = armor.get(id)!.part;
  if (q.value.locks[key] === id) delete q.value.locks[key];
  else {
    q.value.locks[key] = id;
    q.value.excluded = q.value.excluded.filter(v => v !== id);
  }
}
function exclude(id: string) {
  const index = q.value.excluded.indexOf(id);
  if (index !== -1) q.value.excluded.splice(index, 1);
  else {
    if (locked.value.includes(id)) toggleLock(id);
    if (cat.charms.has(id)) q.value.selected = q.value.selected.filter(key => key !== id);
    q.value.excluded.push(id);
  }
}
function numeric(input: HTMLInputElement, min: number, max: number, fallback: number) {
  const n = input.valueAsNumber;
  const value = Number.isInteger(n) ? Math.min(max, Math.max(min, n)) : fallback;
  input.value = value === -999 ? "" : String(value);
  return value;
}
</script>

<template>
  <h2>{{ c.filters }}</h2>
  <SiteControlGroup>
    <span>{{ c.rare }}</span>
    <SiteSelect v-model="q.minRare" :label="c.minRare"
      :options="rareOptions.map(value => ({ value, label: 'R' + value, disabled: value > q.maxRare }))" />–
    <SiteSelect v-model="q.maxRare" :label="c.maxRare"
      :options="rareOptions.map(value => ({ value, label: 'R' + value, disabled: value < q.minRare }))" />
    <label v-if="cat.upgrades" class="eb-check"><input v-model="q.upgrade" type="checkbox" />{{ c.upgrade }}</label>
    <label class="eb-check">{{ c.minDefense }}
      <input type="number" min="0" :value="q.minDefense"
        @change="q.minDefense = numeric($event.target as HTMLInputElement, 0, 99999, 0)" />
    </label>
  </SiteControlGroup>
  <h3>{{ c.resistance }}</h3>
  <SiteControlGroup>
    <label v-for="([key, icon], i) in elements" :key="key" class="eb-field">
      <span class="eb-resistance"><GameIcon :name="icon" /> {{ c[key] }}</span>
      <input type="number" placeholder="—" :value="q.minResistance[i] === -999 ? '' : q.minResistance[i]"
        @change="q.minResistance[i] = numeric($event.target as HTMLInputElement, -999, 999, -999)" />
    </label>
  </SiteControlGroup>
  <SlotEditor v-model="q.reserve" :heading="c.reserve" />
  <h3>{{ c.engine }} · {{ c.limit }}</h3>
  <SiteControlGroup>
    <SiteSelect v-model="q.engine" :label="c.engine" :options="engines.map(value => ({ value, label: c[value] }))" />
    <label class="eb-check">{{ c.limit }}
      <input type="number" min="1" max="500" :value="q.limit"
        @change="q.limit = numeric($event.target as HTMLInputElement, 1, 500, defaultLimit)" />
    </label>
  </SiteControlGroup>
  <h3>{{ c.gear }}</h3>
  <div v-if="locked.length || q.excluded.length" class="eb-row">
    <SiteChip v-for="id in locked" :key="id" small class="selected" @click="toggleLock(id)">{{ c.lock }} · {{ name(id) }} ×</SiteChip>
    <SiteChip v-for="id in q.excluded" :key="id" small @click="exclude(id)">{{ c.exclude }} · {{ name(id) }} ×</SiteChip>
  </div>
  <SiteControlGroup>
    <SiteSelect v-model="part" :label="c.gear"
      :options="[...parts.map(value => ({ value, label: c[value] })), { value: 'fixed', label: c.sources.fixed }]" />
    <SiteSearch v-model="filter" :label="c.gearSearch" />
  </SiteControlGroup>
  <div v-for="p in pieces" :key="p.id" class="eb-row eb-line">
    <div class="eb-grow">
      {{ name(p.id) }} <small>R{{ p.rare }}</small>
      <small v-if="armor.has(p.id)"> · {{ c.defense }} {{ (q.upgrade ? armor.get(p.id)?.upgradedDefense : null) ?? armor.get(p.id)?.defense }}</small>
      <span class="eb-caption">{{ [skillText(p.skills), slotsText(armor.has(p.id) ? armorSlots(cat, p.id, q.upgrade) : p.slots)].filter(Boolean).join(' / ') }}</span>
    </div>
    <SiteChip v-if="armor.has(p.id)" small :pressed="locked.includes(p.id)" @click="toggleLock(p.id)">{{ c.lock }}</SiteChip>
    <SiteChip small :pressed="q.excluded.includes(p.id)" @click="exclude(p.id)">{{ c.exclude }}</SiteChip>
  </div>
  <p v-if="!pieces.length" class="eb-caption">{{ c.empty }}</p>
</template>
