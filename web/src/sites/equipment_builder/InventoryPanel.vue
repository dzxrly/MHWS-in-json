<script setup lang="ts">
import { computed, ref } from "vue";
import { SiteButton, SiteControlGroup, SiteSearch, SiteSelect } from "../../components";
import { contains, slotTypes, useCatalog } from "./catalog";
import type { Conditions } from "./profile";

const q = defineModel<Conditions>({ required: true });
const { c, data, name, skillText, slotLevels } = useCatalog();
const input = ref("");
const type = ref("");
const level = ref(0);
const types = [{ value: "", label: c.any }, ...slotTypes.map(value => ({ value, label: c[value] }))];
const levels = [{ value: 0, label: c.slotLevel }, ...slotLevels.map(value => ({ value, label: "Lv." + value }))];
const filtered = computed(() => data.decorations.filter(d => (!type.value || type.value === d.type) &&
  (!level.value || level.value === d.level) && contains(name(d.id) + " " + skillText(d.skills), input.value)));

function count(id: string) {
  return q.value.inventory[id] ?? (q.value.mineOnly ? 0 : undefined);
}

function enable(id: string, on: boolean) {
  if (!on) q.value.inventory[id] = 0;
  else if (q.value.mineOnly) q.value.inventory[id] = Math.max(1, count(id) ?? 1);
  else delete q.value.inventory[id];
}

function change(id: string, input: HTMLInputElement) {
  if (!input.value) delete q.value.inventory[id];
  else if (Number.isSafeInteger(input.valueAsNumber) && input.valueAsNumber >= 0) q.value.inventory[id] = input.valueAsNumber;
  input.value = String(count(id) ?? "");
}
</script>

<template>
  <div class="eb-row">
    <h2 class="eb-grow">{{ c.inventory }}</h2>
    <label class="eb-check"><input v-model="q.mineOnly" type="checkbox" />{{ c.mineOnly }}</label>
  </div>
  <p class="eb-caption">{{ q.mineOnly ? c.mineHelp : c.unlimitedHelp }}</p>
  <SiteControlGroup>
    <SiteSearch v-model="input" :label="c.jewelSearch" />
    <SiteControlGroup layout="equal" class="eb-inventory-filters">
      <SiteSelect v-model="type" :label="c.slotType" :options="types" />
      <SiteSelect v-model="level" :label="c.slotLevel" :options="levels" />
    </SiteControlGroup>
  </SiteControlGroup>
  <SiteControlGroup>
    <span class="eb-caption eb-grow">{{ filtered.length }} / {{ data.decorations.length }}</span>
    <SiteButton @click="filtered.forEach(d => enable(d.id, true))">{{ c.selectAll }}</SiteButton>
    <SiteButton variant="text" @click="filtered.forEach(d => enable(d.id, false))">{{ c.clear }}</SiteButton>
  </SiteControlGroup>
  <div v-for="d in filtered" :key="d.id" class="eb-row eb-line">
    <label class="eb-check eb-grow">
      <input type="checkbox" :checked="count(d.id) !== 0" @change="enable(d.id, ($event.target as HTMLInputElement).checked)" />
      <span>{{ name(d.id) }} <small>{{ c[d.type] }} Lv.{{ d.level }}</small>
        <span class="eb-caption">{{ skillText(d.skills) }}</span>
      </span>
    </label>
    <input type="number" min="0" :value="count(d.id)" placeholder="∞" :aria-label="name(d.id) + ' · ' + c.quantity"
      @change="change(d.id, $event.target as HTMLInputElement)" />
  </div>
  <p v-if="!filtered.length" class="eb-caption">{{ c.empty }}</p>
</template>
