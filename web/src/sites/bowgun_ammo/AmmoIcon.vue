<script setup lang="ts">
import type { AmmoEntry } from "./types";

defineProps<{ entry: AmmoEntry }>();

// Original 100 px cells in tex000201_0_IMLM4.png, in packed sprite order.
const cells = [32, 66, 67, 68, 69];
// Item VariableColor2 uses app.ColorPreset.TYPE index i at 0x10 + 40*i
// in natives/STM/GUI/colorPreset.gcp.2 (GCPR v2, RGBA, alpha 255).
const colors: Record<string, string> = {
  I_WHITE: "#E9EAEB",
  I_ROSE: "#BF3054",
  I_PINK: "#E68A94",
  I_RED: "#E15057",
  I_VERMILION: "#E16D44",
  I_ORANGE: "#DF9C65",
  I_BROWN: "#B38F48",
  I_YELLOW: "#D9C357",
  I_LEMON: "#E6E600",
  I_MOS: "#3D7F3A",
  I_GREEN: "#47B267",
  I_EMERALD: "#98D9C9",
  I_SKY: "#4EC3E5",
  I_BLUE: "#6687FF",
  I_ULTRAMARINE: "#4C4CD9",
  I_PURPLE: "#9788D1",
};
</script>

<template>
  <span class="ammo-icon" aria-hidden="true" :style="{
    '--ammo-color': colors[entry.icon.color],
    '--ammo-position': `${cells.indexOf(entry.icon.cell) * 100 / (cells.length - 1)}%`,
  }" />
  {{ entry.name }}
  <!-- GUI020007 PNL_EXPHAI0, uvs020007 10:0 uses the original 56 × 72 texture without tint. -->
  <img v-if="entry.group === 'compressed'" class="compressed-ammo" src="/compressed-ammo.png" alt="" />
</template>

<style scoped>
.ammo-icon {
  display: inline-block;
  flex: none;
  width: var(--ammo-icon-size, 26px);
  height: var(--ammo-icon-size, 26px);
  filter: drop-shadow(0 0 0.8px rgb(0 0 0 / 85%));
}
.compressed-ammo {
  flex: none;
  height: var(--ammo-icon-size, 26px);
  width: auto;
}
.ammo-icon::before {
  content: "";
  display: block;
  height: 100%;
  --sprite: url("/ammo-icons.png") var(--ammo-position) 0 / auto 100% no-repeat;
  background: var(--ammo-color) var(--sprite);
  background-blend-mode: multiply;
  mask: var(--sprite);
}
</style>
