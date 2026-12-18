<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from "vue";
import { SiteButton, SiteChip, SiteControlGroup, SiteSelect } from "../../components";
import { modes, plain, useCatalog } from "./catalog";
import { charmKey, type Conditions } from "./profile";
import { canCompleteCharm, canSaveCustomCharm, charmSkillOptions, slotKey, validateCharm } from "./solver/amulets";
import CharmPicker from "./CharmPicker.vue";
import SkillEditor from "./SkillEditor.vue";
import SlotEditor from "./SlotEditor.vue";
import type { Grant, Pattern, Piece } from "./types";

const q = defineModel<Conditions>({ required: true });
const { data, c, charms, patterns, name, level, slotsText } = useCatalog();
const pending = ref<string[]>();
const mine = computed(() => [...q.value.ownedFixed.map(id => charms.get(id)!), ...q.value.owned]);
const remaining = computed(() => data.charms.filter(p => !q.value.ownedFixed.includes(p.id)));
const draft = ref<Piece>();
const editing = ref<string>();
const editor = ref<HTMLElement>();
const rares = [...new Set(data.patterns.map(p => p.rare))].sort((a, b) => b - a);
const maxSkills = Math.max(...data.patterns.map(p => p.pools.length));
const maxSlots = Math.max(...data.patterns.map(p => p.slots.length));
const skillLevels = new Map(data.skills.map(({ id, levels }) =>
  [id, Array.from({ length: Math.max(...levels) }, (_, i) => i + 1)]));
const allowOffPool = ref(false);
const layout = shallowRef<Pattern>();
const layouts = [...new Map(data.patterns.map(p =>
  [[p.rare, p.id, p.pools.length, slotKey(p.slots)].join("|"), p])).values()];
const variants = computed(() => layouts.filter(p => p.id === draft.value?.id && p.rare === draft.value.rare));
const chosen = computed(() => draft.value?.skills.filter(g => g.id) ?? []);
const presets = computed(() => variants.value.filter(p => canCompleteCharm(data, p, chosen.value)));
const rows = computed(() => draft.value?.skills.map(grant => {
  const options = charmSkillOptions(data, layout.value!, chosen.value.filter(g => g !== grant));
  const skills = [{ value: "", label: c.unset }, ...Array.from(options.keys(), value => ({ value, label: name(value) }))];
  const levels = (options.get(grant.id) ?? []).map(value => ({ value, label: level(grant.id, value) }));
  return { grant, options, skills, levels };
}));
const incomplete = computed(() => !allowOffPool.value && chosen.value.length !== draft.value?.skills.length);
const empty = computed(() => !draft.value?.slots.length && !chosen.value.length);
const status = computed(() => draft.value && !incomplete.value ? validateCharm(data, draft.value) : "ok");
const duplicates = computed(() => {
  if (!draft.value || incomplete.value) return false;
  const key = charmKey(draft.value);
  return key !== editing.value && q.value.owned.some(p => charmKey(p) === key);
});
const canSave = computed(() => draft.value && !incomplete.value && !empty.value && !duplicates.value &&
  (allowOffPool.value ? canSaveCustomCharm(data, draft.value) : status.value === "ok"));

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

function chooseLayout(pattern: Pattern, selected: Grant[]) {
  layout.value = pattern;
  const skills = pattern.pools.map((_, i) => selected[i] ?? { id: "", level: 0 });
  draft.value = plain({ id: pattern.id, rare: pattern.rare, slots: pattern.slots, skills });
}

function chooseType(pattern: Pattern) {
  if (allowOffPool.value && draft.value) Object.assign(draft.value, { id: pattern.id, rare: pattern.rare });
  else chooseLayout(layouts.find(p => p.id === pattern.id && p.rare === pattern.rare)!, []);
}

function chooseRare(rare: number) {
  chooseType(layouts.find(p => p.rare === rare)!);
}

function chooseSkill(grant: Grant, id: string, options: Map<string, number[]>) {
  Object.assign(grant, { id, level: id ? options.get(id)![0] : 0 });
}

function toggleMode() {
  const piece = draft.value!;
  allowOffPool.value = !allowOffPool.value;
  if (allowOffPool.value) {
    piece.skills = chosen.value;
    return;
  }
  // Keep the largest compatible subset, preferring the current slots and skill count.
  const slots = slotKey(piece.slots);
  const rank = (p: Pattern) => Number(slotKey(p.slots) === slots) * 2 + Number(p.pools.length === piece.skills.length);
  const candidates = variants.value.toSorted((a, b) => rank(b) - rank(a));
  const subsets: Grant[][] = [[]];
  for (const grant of piece.skills) subsets.push(...subsets.map(list => [...list, grant]));
  for (const skills of subsets.sort((a, b) => b.length - a.length)) {
    const pattern = candidates.find(p => canCompleteCharm(data, p, skills));
    if (pattern) return chooseLayout(pattern, skills);
  }
}

function edit(piece?: Piece) {
  editing.value = piece && charmKey(piece);
  allowOffPool.value = !!piece?.offPool;
  if (piece) {
    draft.value = plain(piece);
    layout.value = variants.value.find(p => p.pools.length === piece.skills.length && slotKey(p.slots) === slotKey(piece.slots));
  } else chooseRare(rares[0]);
  nextTick(() => editor.value?.scrollIntoView({ block: "start" }));
}

function save() {
  if (!draft.value || !canSave.value) return;
  const value = plain(draft.value);
  if (allowOffPool.value && status.value !== "ok") value.offPool = true;
  else delete value.offPool;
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
        <SiteSelect :model-value="draft.id" :label="c.charmType" @update:model-value="chooseType(patterns.get($event)!)"
          :options="[...patterns.values()].filter(p => p.rare === draft?.rare).map(p => ({ value: p.id, label: name(p.id) }))" />
      </div>
    </div>
    <label class="eb-check"><input type="checkbox" :checked="allowOffPool" @change="toggleMode" />{{ c.allowOffPool }}</label>
    <template v-if="allowOffPool">
      <p class="eb-caption">{{ c.offPoolHint }}</p>
      <SkillEditor v-model="draft.skills" :levels="skillLevels" :limit="maxSkills" />
      <SlotEditor v-model="draft.slots" :limit="maxSlots" />
    </template>
    <template v-else>
      <div class="eb-field">
        <span>{{ c.layouts }}</span>
        <div class="eb-row">
          <SiteChip v-for="p in presets" :key="p.pools.length + slotKey(p.slots)" small :pressed="p === layout"
            @click="chooseLayout(p, p.pools.length < draft.skills.length ? chosen : draft.skills)">
            {{ c.skills }} × {{ p.pools.length }} / {{ slotsText(p.slots) || '—' }}
          </SiteChip>
        </div>
      </div>
      <div class="eb-editor">
        <h3>{{ c.skills }}</h3>
        <SiteControlGroup v-for="(row, i) in rows" :key="i">
          <SiteSelect :model-value="row.grant.id" class="eb-grow" searchable :label="`${c.skills} ${i + 1}`"
            :options="row.skills" @update:model-value="chooseSkill(row.grant, $event, row.options)" />
          <SiteSelect v-if="row.grant.id" v-model="row.grant.level"
            :label="name(row.grant.id) + ' ' + c.level" :options="row.levels" />
        </SiteControlGroup>
      </div>
    </template>
    <p role="status" :class="incomplete || (status === 'ok' && !duplicates && !empty) ? 'eb-caption' : 'eb-error'">
      {{ incomplete ? c.pickSkills : empty ? c.emptyCharm : duplicates ? c.already : c.validation[status] }}
    </p>
    <div class="eb-row">
      <SiteButton variant="filled" :disabled="!canSave" @click="save">{{ c.save }}</SiteButton>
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
