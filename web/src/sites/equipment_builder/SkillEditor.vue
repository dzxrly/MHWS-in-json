<script setup lang="ts">
import { computed } from "vue";
import { SiteButton, SiteControlGroup, SiteSelect } from "../../components";
import { useCatalog } from "./catalog";
import type { Grant } from "./types";

const props = defineProps<{ levels: ReadonlyMap<string, number[]>; limit?: number }>();
const grants = defineModel<Grant[]>({ required: true });
const { c, name, level } = useCatalog();
const ids = computed(() => [...props.levels.keys()]);
const used = computed(() => new Set(grants.value.map(g => g.id)));
const nextSkill = computed(() => props.limit !== undefined && grants.value.length >= props.limit
  ? undefined : ids.value.find(id => !used.value.has(id)));

function skillOptions(current: string) {
  return ids.value.map(value => ({ value, label: name(value), disabled: value !== current && used.value.has(value) }));
}

function chooseSkill(grant: Grant, id: string) {
  if (grant.id !== id) Object.assign(grant, { id, level: props.levels.get(id)![0] });
}

function addSkill() {
  const id = nextSkill.value;
  if (id) grants.value.push({ id, level: props.levels.get(id)![0] });
}
</script>

<template>
  <div class="eb-editor">
    <SiteControlGroup class="eb-editor-heading">
      <h3>{{ c.skills }}</h3>
      <SiteButton variant="text" icon="plus" :disabled="!nextSkill" @click="addSkill">{{ c.addSkill }}</SiteButton>
    </SiteControlGroup>
    <SiteControlGroup v-for="(g, i) in grants" :key="i">
      <SiteSelect :model-value="g.id" class="eb-grow" searchable :label="c.skills" :options="skillOptions(g.id)"
        @update:model-value="chooseSkill(g, $event)" />
      <SiteSelect v-model="g.level" :label="c.level"
        :options="levels.get(g.id)!.map(value => ({ value, label: level(g.id, value) }))" />
      <SiteButton variant="icon" icon="close" :aria-label="c.remove + ' ' + name(g.id)" @click="grants.splice(i, 1)" />
    </SiteControlGroup>
  </div>
</template>
