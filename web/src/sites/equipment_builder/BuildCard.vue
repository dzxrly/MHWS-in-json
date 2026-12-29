<script setup lang="ts">
import { computed } from "vue";
import { GameIcon, Icon, SiteButton } from "../../components";
import { elements, parts, useCatalog, weaponIcons } from "./catalog";
import { currentWeapon, type Favorite } from "./profile";
import type { Grant } from "./types";

const props = defineProps<{ item: Favorite; saved: boolean }>();
defineEmits<{ favorite: []; lock: [id: string] }>();
const cat = useCatalog();
const { c, name, skills, level, slotsText, skillText } = cat;
const build = computed(() => props.item.build);
const pieces = computed(() => {
  const weapon = currentWeapon(cat, props.item.weapon);
  const { armor, charm } = build.value;
  return [
    { ...weapon, label: c.weapon },
    ...armor.map((id, i) => ({ ...cat.armor.get(id)!, label: c[parts[i]] })),
    ...(charm ? [{ ...charm, label: c.charms }] : []),
  ];
});
const groups = computed(() => {
  const requested = new Set(props.item.targets.map(t => t.id));
  return [
    { title: c.skills, list: build.value.skills.filter(g => requested.has(g.id)) },
    { title: c.extra, list: build.value.skills.filter(g => !requested.has(g.id)) },
  ].filter(group => group.list.length);
});

function effect(g: Grant) {
  const s = skills.get(g.id)!;
  const n = s.levels.findLast(n => n <= g.level);
  if (s.category === "SERIES" || s.category === "GROUP") {
    return n ? c.active + " " + level(g.id, n) : c.inactive + " " + g.level + "/" + s.levels[0];
  }
  return level(g.id, Math.min(g.level, Math.max(...s.levels)));
}

function decorations(piece: number) {
  return build.value.placements.filter(p => p.piece === piece).sort((a, b) => a.slot - b.slot);
}
</script>

<template>
  <article class="eb-build">
    <header class="eb-row">
      <span class="eb-source" :class="{ theory: build.source === 'theory' }">{{ c.sources[build.source] }}</span>
      <strong>{{ c.defense }} {{ build.defense }}</strong>
      <span>{{ c.free }} {{ build.free.length }}</span>
      <Icon v-if="saved" name="bookmark" />
    </header>
    <div class="eb-stack">
      <div class="eb-row">
        <span v-for="([key, icon], i) in elements" :key="key" class="eb-resistance">
          <GameIcon :name="icon" /> {{ c[key] }} {{ build.resistance[i] }}
        </span>
        <span v-if="item.upgrade">{{ c.upgrade }}</span>
      </div>
      <div v-for="(piece, i) in pieces" :key="i" class="eb-piece">
        <div>
          <small>
            <GameIcon v-if="i === 0" :name="weaponIcons[item.weapon.type]" />
            {{ piece.label }}{{ i === 0 ? ' · ' + cat.labels.weaponTypes[item.weapon.type] : '' }}
          </small>
          <small v-if="piece.offPool" class="eb-error"> · {{ c.offPool }}</small>
          <strong>{{ name(piece.id) }}</strong>
          <span v-if="i === 0 || i === 6" class="eb-caption">{{ skillText(piece.skills) }}</span>
        </div>
        <div class="eb-row">
          <span v-for="placed in decorations(i)" :key="placed.slot" class="eb-gem">{{ name(placed.id) }}</span>
        </div>
        <SiteButton v-if="i > 0 && i < 6" variant="text" @click="$emit('lock', piece.id)">{{ c.lockSearch }}</SiteButton>
      </div>
      <p v-if="build.free.length">{{ c.free }} · {{ slotsText(build.free) }}</p>
      <div v-for="group in groups" :key="group.title">
        <h3>{{ group.title }}</h3>
        <div class="eb-row">
          <span v-for="g in group.list" :key="g.id" class="eb-effect"
            :class="{ inactive: g.level < skills.get(g.id)!.levels[0] }">{{ name(g.id) }} {{ effect(g) }}</span>
        </div>
      </div>
      <SiteButton icon="bookmark" :aria-pressed="saved" @click="$emit('favorite')">
        {{ saved ? c.unfavorite : c.favorite }}
      </SiteButton>
    </div>
  </article>
</template>
