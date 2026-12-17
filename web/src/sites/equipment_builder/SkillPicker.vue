<script setup lang="ts">
import { computed, ref } from "vue";
import { SiteChip, SiteSearch } from "../../components";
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

function toggle(id: string, n: number) {
  const index = targets.value.findIndex(t => t.id === id);
  if (index === -1) targets.value.push({ id, level: n });
  else if (targets.value[index].level === n) targets.value.splice(index, 1);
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
        @click="toggle(s.id, selected.get(s.id) ?? s.levels[0])">{{ name(s.id) }}</button>
      <div class="eb-levels">
        <button v-for="n in s.levels" :key="n" :aria-label="name(s.id) + ' ' + level(s.id, n)"
          :class="{ reached: (selected.get(s.id) ?? 0) > n }" :aria-pressed="selected.get(s.id) === n"
          @click="toggle(s.id, n)">{{ s.category === 'GROUP' || s.category === 'SERIES' ? level(s.id, n) : n }}</button>
      </div>
    </div>
  </div>
  <p v-if="!matches.length" class="eb-caption">{{ c.empty }}</p>
</template>
