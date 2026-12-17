<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { SiteChip, SiteSearch, SiteSelect } from "../../components";
import { categories, contains, useCatalog } from "./catalog";
import type { Grant, Skill } from "./types";

const { data, name, c, level } = useCatalog();
const targets = defineModel<Grant[]>({ required: true });
const filter = ref("");
const category = ref<Skill["category"] | "any">("any");
const selected = computed(() => new Map(targets.value.map(t => [t.id, t.level])));
const matches = computed(() => data.skills.filter(s =>
  (category.value === "any" || category.value === s.category) && contains(name(s.id) + " " + s.id, filter.value)));
const groups = computed(() => categories.map(key => ({
  key, skills: matches.value.filter(s => s.category === key),
})).filter(group => group.skills.length));

const narrow = ref(false);
let media: MediaQueryList | undefined;
function syncWidth() {
  narrow.value = !!media?.matches;
}
onMounted(() => {
  media = window.matchMedia("(max-width: 580px)");
  syncWidth();
  media.addEventListener("change", syncWidth);
});
onUnmounted(() => media?.removeEventListener("change", syncWidth));

function setLevel(id: string, n: number | null) {
  const index = targets.value.findIndex(t => t.id === id);
  if (n === null) {
    if (index !== -1) targets.value.splice(index, 1);
  } else if (index === -1) targets.value.push({ id, level: n });
  else targets.value[index].level = n;
}
</script>

<template>
  <SiteSearch v-model="filter" :label="c.skillSearch" />
  <div class="eb-row">
    <SiteChip v-for="key in (['any', ...categories] as const)" :key="key" small
      :pressed="category === key" @click="category = key">{{ c[key] }}</SiteChip>
    <span class="eb-caption">{{ matches.length }}</span>
  </div>
  <div v-for="group in groups" :key="group.key" class="eb-skills">
    <h3 v-if="groups.length > 1">{{ c[group.key] }}</h3>
    <div v-for="s in group.skills" :key="s.id" class="eb-skill" :class="{ chosen: selected.has(s.id) }">
      <button class="eb-name" :aria-pressed="selected.has(s.id)"
        @click="setLevel(s.id, selected.has(s.id) ? null : s.levels[0])">{{ name(s.id) }}</button>
      <SiteSelect v-if="narrow" class="eb-level-select" :label="name(s.id) + ' ' + c.level"
        :model-value="selected.get(s.id) ?? null"
        :options="[{ value: null, label: c.unset }, ...s.levels.map(value => ({ value, label: level(s.id, value) }))]"
        @update:model-value="setLevel(s.id, $event)" />
      <div v-else class="eb-levels">
        <button v-for="n in s.levels" :key="n" :aria-label="name(s.id) + ' ' + level(s.id, n)"
          :class="{ reached: (selected.get(s.id) ?? 0) > n }" :aria-pressed="selected.get(s.id) === n"
          @click="setLevel(s.id, selected.get(s.id) === n ? null : n)">{{ s.category === 'GROUP' || s.category === 'SERIES' ? level(s.id, n) : n }}</button>
      </div>
    </div>
  </div>
  <p v-if="!matches.length" class="eb-caption">{{ c.empty }}</p>
</template>
