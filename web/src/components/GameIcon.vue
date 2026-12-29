<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ name?: string | null }>();
// One row of 100 px cells, in weapon ID order followed by ammo, elements, ailments and navigation icons.
const names = [
  "Wp00", "Wp01", "Wp02", "Wp03", "Wp04", "Wp05", "Wp06",
  "Wp07", "Wp08", "Wp09", "Wp10", "Wp11", "Wp12", "Wp13", "Ammo",
  "FIRE", "WATER", "ELEC", "ICE", "DRAGON", "POISON", "PARALYSE", "SLEEP", "BLAST", "STAMINA", "STUN",
  "Quest", "Paw", "Star", "Download", "Armor",
];
const cell = computed(() => names.indexOf(props.name ?? ""));
const texture = `url(${import.meta.env.BASE_URL}game-icons.png)`;
</script>

<template>
  <span v-if="cell >= 0" class="game-icon" :class="{ monochrome: cell <= 14 || cell >= 26 }" aria-hidden="true"
    :style="{ background: `${texture} ${cell * 100 / (names.length - 1)}% 0 / auto 100% no-repeat` }" />
</template>

<style scoped>
.game-icon {
  display: inline-block;
  vertical-align: middle;
  flex: none;
  width: var(--game-icon-size, 1.4em);
  height: var(--game-icon-size, 1.4em);
}
.monochrome {
  filter: drop-shadow(0 0 0.8px rgb(0 0 0 / 85%));
}
</style>
