<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { SiteButton, SiteChip, SiteSelect } from "../../components";
import { modes, plain, useCatalog } from "./catalog";
import { charmKey, type Conditions } from "./profile";
import { validateCharm } from "./solver/amulets";
import CharmPicker from "./CharmPicker.vue";
import SkillEditor from "./SkillEditor.vue";
import SlotEditor from "./SlotEditor.vue";
import type { Pattern, Piece } from "./types";

const q = defineModel<Conditions>({ required: true });
const { data, c, charms, patterns, name, slotsText } = useCatalog();
const pending = ref<string[]>();
const mine = computed(() => [...q.value.ownedFixed.map(id => charms.get(id)!), ...q.value.owned]);
const remaining = computed(() => data.charms.filter(p => !q.value.ownedFixed.includes(p.id)));
const draft = ref<Piece>();
const editing = ref<string>();
const editor = ref<HTMLElement>();
const rares = [...new Set(data.patterns.map(p => p.rare))].sort((a, b) => b - a);
const skillLevels = new Map<string, number[]>();
for (const { id, level } of Object.values(data.pools).flat()) {
  const levels = skillLevels.get(id);
  if (!levels) skillLevels.set(id, [level]);
  else if (!levels.includes(level)) levels.push(level);
}
for (const levels of skillLevels.values()) levels.sort((a, b) => a - b);
const status = computed(() => draft.value ? validateCharm(data, draft.value) : "ok");
const duplicates = computed(() => {
  if (!draft.value) return false;
  const key = charmKey(draft.value);
  return key !== editing.value && q.value.owned.some(p => charmKey(p) === key);
});
const presets = computed(() => {
  const variants = data.patterns.filter(p => p.id === draft.value?.id && p.rare === draft.value.rare);
  return [...new Map(variants.map(p => [p.pools.length + "-" + slotsText(p.slots), p])).values()];
});

// The filters tab can exclude a talisman while the add panel stays mounted.
watch(() => q.value.excluded.slice(), excluded => {
  if (pending.value) pending.value = pending.value.filter(id => !excluded.includes(id));
});

function addFixed() {
  if (!pending.value?.length) return;
  q.value.ownedFixed.push(...pending.value);
  q.value.selected.push(...pending.value);
  pending.value = undefined;
}

function setup(pattern: Pattern) {
  const chosen = new Set<string>();
  const skills = pattern.pools.map(pool => {
    const grant = data.pools[pool].find(g => !chosen.has(g.id))!;
    chosen.add(grant.id);
    return grant;
  });
  draft.value = plain({ id: pattern.id, rare: pattern.rare, slots: pattern.slots, skills });
}

function chooseRare(rare: number) {
  setup(data.patterns.find(p => p.rare === rare)!);
}

function edit(piece?: Piece) {
  editing.value = piece && charmKey(piece);
  if (piece) draft.value = plain(piece);
  else chooseRare(rares[0]);
  nextTick(() => editor.value?.scrollIntoView({ block: "start" }));
}

function save() {
  if (!draft.value || status.value !== "ok" || duplicates.value) return;
  const value = plain(draft.value);
  if (editing.value) {
    const selected = q.value.selected.indexOf(editing.value);
    if (selected !== -1) q.value.selected[selected] = charmKey(value);
    const index = q.value.owned.findIndex(p => charmKey(p) === editing.value);
    q.value.owned[index] = value;
  } else {
    q.value.owned.push(value);
    q.value.selected.push(charmKey(value));
  }
  draft.value = undefined;
}

function remove(piece: Piece) {
  if (!confirm(c.confirmDelete)) return;
  const fixed = charms.has(piece.id);
  const key = fixed ? piece.id : charmKey(piece);
  q.value.selected = q.value.selected.filter(k => k !== key);
  if (fixed) q.value.ownedFixed = q.value.ownedFixed.filter(id => id !== key);
  else q.value.owned = q.value.owned.filter(p => charmKey(p) !== key);
}
</script>

<template>
  <h2>{{ c.charms }}</h2>
  <SiteSelect v-model="q.mode" :label="c.charms" :options="modes.map(value => ({ value, label: c.modes[value] }))" />
  <div class="eb-row charm-actions">
    <h3 class="eb-grow">{{ c.myCharms }} · {{ mine.length }}</h3>
    <template v-if="!draft && !pending">
      <SiteButton icon="plus" :disabled="!remaining.length" @click="pending = []">
        {{ c.addFixedCharm }}
      </SiteButton>
      <SiteButton icon="plus" :disabled="!rares.length" @click="edit()">
        {{ c.addRandomCharm }}
      </SiteButton>
    </template>
  </div>
  <div v-if="pending" class="eb-inset eb-stack">
    <h3>{{ c.addFixedCharm }}</h3>
    <CharmPicker v-model="pending" :pieces="remaining" :excluded="q.excluded" selectable />
    <div class="eb-row fixed-actions">
      <SiteButton variant="filled" :disabled="!pending.length" @click="addFixed">{{ c.addSelected }} · {{ pending.length }}</SiteButton>
      <SiteButton variant="text" @click="pending = undefined">{{ c.cancel }}</SiteButton>
    </div>
  </div>
  <div v-if="draft" ref="editor" class="eb-stack eb-inset charm-editor">
    <div class="eb-fields">
      <div class="eb-field">{{ c.rare }}
        <SiteSelect :model-value="draft.rare" :label="c.rare" @update:model-value="chooseRare"
          :options="rares.map(value => ({ value, label: 'R' + value }))" />
      </div>
      <div class="eb-field">{{ c.charmType }}
        <SiteSelect :model-value="draft.id" :label="c.charmType" @update:model-value="setup(patterns.get($event)!)"
          :options="[...patterns.values()].filter(p => p.rare === draft?.rare).map(p => ({ value: p.id, label: name(p.id) }))" />
      </div>
    </div>
    <div class="eb-field">
      <span>{{ c.layouts }}</span>
      <div class="eb-row">
        <SiteChip v-for="p in presets" :key="p.pools.length + slotsText(p.slots)" small @click="setup(p)">
          {{ c.skills }} × {{ p.pools.length }} / {{ slotsText(p.slots) || '—' }}
        </SiteChip>
      </div>
    </div>
    <SkillEditor v-model="draft.skills" :levels="skillLevels" />
    <SlotEditor v-model="draft.slots" />
    <p role="status" :class="status === 'ok' && !duplicates ? 'eb-caption' : 'eb-error'">
      {{ duplicates ? c.already : c.validation[status] }}
    </p>
    <div class="eb-row">
      <SiteButton variant="filled" :disabled="status !== 'ok' || duplicates" @click="save">{{ c.save }}</SiteButton>
      <SiteButton variant="text" @click="draft = undefined">{{ c.cancel }}</SiteButton>
    </div>
  </div>
  <CharmPicker v-if="mine.length" v-model="q.selected" :pieces="mine" :excluded="q.excluded" :selectable="q.mode === 'owned'">
    <template #default="{ piece, fixed }">
      <div class="row-actions">
        <SiteButton v-if="!fixed" variant="text" :disabled="!!draft || !!pending" @click="edit(piece)">{{ c.edit }}</SiteButton>
        <SiteButton variant="text" :disabled="!!draft || !!pending" @click="remove(piece)">{{ c.remove }}</SiteButton>
      </div>
    </template>
  </CharmPicker>
</template>

<style scoped>
.charm-actions h3 { flex-basis: 145px; }
.charm-editor { scroll-margin-top: calc(var(--header-height) + 12px); }
.charm-actions button { padding-inline: 12px; }
.row-actions button { padding-inline: 8px; }
.fixed-actions {
  position: sticky;
  bottom: 0;
  padding-block: 8px;
  background: var(--surface-lowest);
}
@media (max-width: 840px) {
  .fixed-actions { bottom: calc(74px + env(safe-area-inset-bottom)); }
}
@media (max-width: 580px) {
  .charm-actions h3 { flex-basis: 100%; }
  .charm-actions button { flex: auto; }
  .fixed-actions button { padding-inline: 12px; }
}
</style>
