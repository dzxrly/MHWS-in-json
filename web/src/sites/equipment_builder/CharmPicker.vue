<script setup lang="ts">
import { computed, ref } from "vue";
import { SiteButton, SiteControlGroup, SiteSearch, searchMatcher } from "../../components";
import { useCatalog } from "./catalog";
import { charmKey } from "./profile";
import type { Piece } from "./types";

const props = defineProps<{ pieces: Piece[]; excluded: string[]; selectable: boolean }>();
const selected = defineModel<string[]>({ required: true });
const { c, charms, name, skillText, slotsText } = useCatalog();
const query = ref("");

const rows = computed(() => props.pieces.map(piece => {
  const fixed = charms.has(piece.id);
  const key = fixed ? piece.id : charmKey(piece);
  const type = fixed ? c.sources.fixed : c.randomCharm;
  const title = name(piece.id);
  const description = [skillText(piece.skills), slotsText(piece.slots)].filter(Boolean).join(" / ");
  return { key, piece, fixed, title, type, description, text: [title, description, type, piece.offPool && c.offPool].filter(Boolean).join(" ") };
}));
const filtered = computed(() => {
  const matches = searchMatcher(query.value);
  return rows.value.filter(row => matches(row.text));
});
const available = computed(() => filtered.value.map(row => row.key).filter(key => !props.excluded.includes(key)));

function selectAll(on: boolean) {
  const keys = new Set(selected.value);
  for (const key of available.value) {
    if (on) keys.add(key);
    else keys.delete(key);
  }
  selected.value = [...keys];
}
</script>

<template>
  <div class="charm-list">
    <SiteControlGroup class="toolbar">
      <SiteSearch v-model="query" :label="c.charmSearch" />
      <div v-if="selectable" class="eb-row">
        <span class="eb-caption">{{ c.selected }} {{ selected.length }}</span>
        <SiteButton variant="text" :disabled="!available.length" @click="selectAll(true)">{{ c.selectAll }}</SiteButton>
        <SiteButton variant="text" :disabled="!available.length || !selected.length" @click="selectAll(false)">{{ c.clear }}</SiteButton>
      </div>
    </SiteControlGroup>
    <div v-for="row in filtered" :key="row.key" class="eb-row charm">
      <label class="eb-check eb-grow" :class="{ readonly: !selectable || excluded.includes(row.key) }">
        <input v-if="selectable" v-model="selected" type="checkbox" :value="row.key" :disabled="excluded.includes(row.key)" />
        <span>
          <strong>{{ row.title }}</strong> <small>{{ row.type }} · R{{ row.piece.rare }}</small>
          <small v-if="row.piece.offPool" class="eb-error"> · {{ c.offPool }}</small>
          <small v-if="excluded.includes(row.key)" class="eb-error"> · {{ c.excluded }}</small>
          <span class="eb-caption">{{ row.description }}</span>
        </span>
      </label>
      <slot :piece="row.piece" :fixed="row.fixed" />
    </div>
    <p v-if="!filtered.length" role="status" class="eb-caption">{{ c.empty }}</p>
  </div>
</template>

<style scoped>
.toolbar { margin-bottom: 8px; }
.toolbar .eb-row { margin-inline-start: auto; }
.toolbar button { padding-inline: 8px; }
.charm { padding-block: 6px; border-top: 1px solid var(--divider); }
.charm .eb-check { min-height: 40px; }
.charm .readonly { cursor: default; }
.charm input { scroll-margin-block: calc(var(--header-height) + 8px) 160px; }
</style>
