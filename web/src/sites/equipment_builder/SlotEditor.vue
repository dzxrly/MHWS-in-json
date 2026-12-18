<script setup lang="ts">
import { SiteButton, SiteControlGroup, SiteSelect } from "../../components";
import { slotTypes, useCatalog } from "./catalog";
import type { Slot } from "./types";

defineProps<{ weaponOnly?: boolean; heading?: string; limit?: number }>();
const slots = defineModel<Slot[]>({ required: true });
const { c, slotLevels } = useCatalog();
const types = slotTypes.map(value => ({ value, label: c[value] }));
const levels = slotLevels.map(value => ({ value, label: "Lv." + value }));
</script>

<template>
  <div class="eb-editor">
    <SiteControlGroup class="eb-editor-heading">
      <h3>{{ heading ?? c.slots }}</h3>
      <SiteButton variant="text" icon="plus" :disabled="limit !== undefined && slots.length >= limit"
        @click="slots.push({ type: weaponOnly ? 'weapon' : 'armor', level: weaponOnly ? 3 : 1 })">
        {{ c.addSlot }}
      </SiteButton>
    </SiteControlGroup>
    <div v-if="slots.length" class="eb-row">
      <SiteControlGroup v-for="(slot, i) in slots" :key="i" layout="joined">
        <SiteSelect v-if="!weaponOnly" v-model="slot.type" :label="`${c.slotType} ${i + 1}`" :options="types" />
        <SiteSelect v-model="slot.level" :label="`${c.slotLevel} ${i + 1}`" :options="levels" />
        <SiteButton variant="icon" icon="close"
          :aria-label="`${c.remove} ${heading ?? c.slots} ${i + 1}`" @click="slots.splice(i, 1)" />
      </SiteControlGroup>
    </div>
  </div>
</template>
