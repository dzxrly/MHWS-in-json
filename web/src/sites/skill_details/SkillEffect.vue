<script setup lang="ts">
import { computed, ref } from "vue";
import { SiteButton } from "../../components";
import { formatDecimalText } from "../../composables/numbers";
import { messages, useLocale } from "../../i18n";
import type { Effect, SkillLevelColumn } from "./types";

const props = defineProps<{ effect: Effect; columns: SkillLevelColumn[] }>();
const meaningFields = [["作用于", "affects"], ["计算", "operation"], ["条件", "conditions"]] as const;
const copy = messages(useLocale()).skill_details;
const highlighted = ref<number | null>(null);

const meaning = computed(() => meaningFields.filter(([field]) => props.effect.meaning[field]));
const plain = computed(() => {
  const rows = props.effect.rows;
  return rows.length === 1 && !rows[0].applies && !rows[0].situation;
});
const rows = computed(() =>
  props.effect.rows.map((row) => {
    const cells = props.columns.map(({ level, overLimit }) => {
      const value = row.values[level];
      if (!value) return { level, overLimit, text: "—", kind: "missing" };
      return { level, overLimit, text: formatDecimalText(value.text), kind: value.unsure ? "unsure" : "", unsure: value.unsure };
    });
    return { ...row, cells };
  }),
);
const basis = computed(() =>
  [
    [copy.code, props.effect.code],
    [copy.source, props.effect.meaning["依据"]],
    [copy.key, props.effect.key],
  ].filter(([, value]) => value),
);
function highlight(level: number) {
  highlighted.value = highlighted.value === level ? null : level;
}
</script>

<template>
  <section class="effect surface">
    <div class="effect-head">
      <h3>{{ effect.name }}</h3>
      <span v-if="effect.meaning['单位']" class="badge unit">{{ formatDecimalText(effect.meaning["单位"]) }}</span>
      <span v-if="effect.written" class="badge" :title="copy.writtenTitle">{{ copy.written }}</span>
    </div>
    <dl v-if="meaning.length" class="meaning">
      <template v-for="[field, label] in meaning" :key="field">
        <dt>{{ copy.meaning[label] }}</dt>
        <dd>{{ formatDecimalText(effect.meaning[field]) }}</dd>
      </template>
    </dl>
    <div class="table-wrap">
      <table class="values data-table">
        <thead>
          <tr>
            <th class="case" scope="col">{{ plain ? copy.applies : copy.appliesSituation }}</th>
            <th
              v-for="column in columns"
              :key="column.level"
              scope="col"
              :class="{ 'over-limit': column.overLimit, hl: highlighted === column.level }"
            >
              <SiteButton variant="text" class="level-button" :title="copy.highlight"
                :aria-pressed="highlighted === column.level" @click="highlight(column.level)">
                <span>{{ column.label }}</span>
                <span v-if="column.overLimit" class="level-kind">{{ copy.overLimitColumn }}</span>
              </SiteButton>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.applies + '\u0000' + row.situation">
            <td class="case">
              <span class="applies">{{ row.applies || (row.situation ? "" : copy.all) }}</span>
              <span v-if="row.situation" class="situation">{{ formatDecimalText(row.situation) }}</span>
            </td>
            <td
              v-for="cell in row.cells"
              :key="cell.level"
              class="v"
              :class="[cell.kind, { 'over-limit': cell.overLimit, hl: highlighted === cell.level }]"
              :title="cell.unsure ? copy.unsure : undefined"
            >
              {{ cell.text }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <details class="basis">
      <summary>{{ copy.evidence }}</summary>
      <dl>
        <template v-for="[name, value] in basis" :key="name">
          <dt>{{ name }}</dt>
          <dd>{{ value }}</dd>
        </template>
      </dl>
    </details>
  </section>
</template>

<style scoped>
.effect {
  padding: 20px 24px 16px;
  min-width: 0;
}
.effect-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 10px;
}
.effect-head h3 {
  overflow-wrap: anywhere;
  font-size: 18px;
  font-weight: 650;
  line-height: 1.5;
}
.badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: var(--shape-s);
  line-height: 1.4;
  font-size: 12px;
  background: var(--secondary-container);
  color: var(--on-secondary-container);
}
.badge.unit {
  background: var(--primary-container);
  color: var(--on-primary-container);
}
.meaning {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 4px 14px;
  margin: 10px 0 0;
  font-size: 13.5px;
  line-height: 1.7;
}
.meaning dt {
  color: var(--primary);
  font-weight: 600;
}
.meaning dd {
  margin: 0;
  color: var(--on-surface-variant);
}
.table-wrap {
  margin-top: 14px;
  overflow-x: auto;
  border-radius: var(--shape-l);
  background: var(--surface-lowest);
  border: 1px solid var(--divider);
}
.values {
  font-size: 14px;
}
.values th,
.values td {
  padding: 8px 14px;
  text-align: left;
}
.values thead th {
  white-space: nowrap;
  text-align: right;
}
.values thead th.case {
  text-align: left;
}
.values thead th:has(.level-button) {
  padding: 2px 6px;
}
.level-button {
  min-height: 36px;
  padding: 4px 8px;
  color: inherit;
  font: inherit;
}
.values th.over-limit {
  background: var(--tertiary-container);
  color: var(--on-tertiary-container);
}
.over-limit .level-button {
  flex-direction: column;
  gap: 0;
  align-items: flex-end;
}
.level-kind {
  font-size: 12px;
}
.values td.case {
  min-width: 120px;
  max-width: 420px;
  color: var(--on-surface-variant);
  font-size: 13px;
}
.values td.case .applies {
  color: var(--on-surface);
}
.values td.case .situation {
  display: block;
}
.values td.v {
  text-align: right;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  min-width: 64px;
  color: var(--on-surface);
}
.values td.v.missing {
  color: var(--outline-variant);
}
.values td.v.unsure:not(.over-limit.hl) {
  background: var(--unsure-soft);
}
.values td.v.over-limit:not(.unsure, .hl) {
  background: color-mix(in srgb, var(--tertiary-container) 28%, var(--surface-lowest));
}
.values th.hl, .values td.hl {
  background: var(--primary-container);
  color: var(--on-primary-container);
}
.values tbody tr:last-child td {
  border-bottom: none;
}
.basis {
  margin-top: 10px;
  font-size: 13px;
}
.basis dl {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 2px 12px;
  margin: 8px 0 2px;
}
.basis dt {
  color: var(--on-surface-variant);
}
.basis dd {
  margin: 0;
  font-family: var(--mono);
  font-size: 12px;
  color: var(--on-surface-variant);
  word-break: break-all;
}
@media (max-width: 479px) {
  .effect {
    padding: 16px 16px 12px;
  }
}
</style>
