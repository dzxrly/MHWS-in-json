<script setup lang="ts">
import { computed, ref, useId, watch } from "vue";
import { GameIcon, SiteChip, SiteSelect } from "../../components";
import { useLocale, translator } from "../../i18n";
import type { CombatState, TargetCombat } from "./catalog";
import { number, rate } from "./format";
import { combatReadout, stateText } from "./combat_readout";

const props = defineProps<{ combat: TargetCombat }>();
const t = translator(useLocale(), "missions");
const id = useId();
const showBreakdown = ref(false);
const players = ref(1);
const state = ref<CombatState>("normal");
const grade = ref(0);
// -2 compares actions, -1 is the ordinary action without a specific modifier.
const actionIndex = ref(-2);
const phase = ref("");
const party = computed(() => props.combat.parties.find((entry) => entry.players === players.value) ?? props.combat.parties[0]);
const totals = computed(() => party.value.states[state.value] ?? party.value.states.normal);
const gradeIndex = computed(() => props.combat.grades.findIndex((entry) => entry.grade === grade.value));
const actions = computed(() => props.combat.actions ?? []);
const actionOptions = computed(() => [
  { value: -2, label: t("actionRange") },
  { value: -1, label: t("defaultAction") },
  ...actions.value.map(({ name }, i) => ({ value: i, label: name })),
]);
const shownActions = computed(() => actionIndex.value === -2
  ? [undefined, ...actions.value]
  : [actions.value[actionIndex.value]]);
const phaseOptions = computed(() => Object.keys(props.combat.phases ?? {}).map(label => ({ label, value: label })));
const readout = computed(() => combatReadout(props.combat, party.value, state.value, gradeIndex.value, shownActions.value, phase.value, t));
const partyOptions = computed(() => props.combat.parties.map(({ players }) => ({
  value: players,
  label: String(players),
})));
const gradeOptions = computed(() => props.combat.grades.map(({ grade, probability }) => ({
  value: grade,
  label: t("gradeOption", { label: gradeName(grade), probability: number(probability) }),
})));

watch(() => props.combat, (combat) => {
  showBreakdown.value = false;
  actionIndex.value = -2;
  phase.value = phaseOptions.value[0]?.value ?? "";
  players.value = party.value.players;
  if (!party.value.states[state.value]) state.value = "normal";
  if (gradeIndex.value < 0) grade.value = (combat.grades.find((entry) => entry.grade === 0) ?? combat.grades[0]).grade;
}, { immediate: true });

function gradeName(value: number) {
  if (props.combat.grades.length === 1) return t("fixedGrade");
  return value === 0 ? t("middleGrade") : t("grade", { value: value > 0 ? `+${value}` : value });
}
</script>

<template>
  <section class="mission-combat" :aria-label="t('actionMultipliers')">
    <div class="combat-heading">
      <h4>{{ t("actionMultipliers") }}</h4>
      <button v-if="combat.factors" class="rate-help" type="button" :title="t('breakdown')"
        :aria-label="t('breakdown')" :aria-controls="`${id}-breakdown`" :aria-expanded="showBreakdown"
        @click="showBreakdown = !showBreakdown"><span aria-hidden="true">?</span></button>
    </div>
    <div class="rate-controls">
      <div class="button-group" role="group" :aria-label="t('monsterState')">
        <SiteChip v-for="(_, key) in party.states" :key="key"
          :pressed="state === key" @click="state = key">{{ t(stateText[key]) }}</SiteChip>
      </div>
      <div class="rate-field">
        <label :for="`${id}-players`">{{ t("partySize") }}</label>
        <SiteSelect :id="`${id}-players`" v-model="players" :label="t('partySize')" :options="partyOptions" :disabled="partyOptions.length === 1" />
      </div>
      <div class="rate-field">
        <label :for="`${id}-grade`">{{ t("attackGrade") }}</label>
        <SiteSelect :id="`${id}-grade`" v-model="grade" :label="t('attackGrade')" :options="gradeOptions" :disabled="gradeOptions.length === 1" />
      </div>
      <div v-if="actions.length" class="rate-field action-field">
        <label :for="`${id}-action`">{{ t("action") }}</label>
        <SiteSelect :id="`${id}-action`" v-model="actionIndex" :label="t('action')" :options="actionOptions" />
      </div>
      <div v-if="phaseOptions.length" class="rate-field">
        <label :for="`${id}-phase`">{{ t("phase") }}</label>
        <SiteSelect :id="`${id}-phase`" v-model="phase" :label="t('phase')" :options="phaseOptions" />
      </div>
    </div>
    <div class="rate-readout" aria-live="polite" aria-atomic="true">
      <dl class="rate-primary">
        <div v-for="metric in readout.primary" :key="metric.label"><dt>{{ metric.label }}</dt><dd>{{ metric.display }}</dd></div>
      </dl>
      <dl class="rate-secondary">
        <div v-for="metric in readout.secondary" :key="metric.label"><dt>{{ metric.label }}</dt><dd>{{ metric.display }}</dd></div>
      </dl>
    </div>
    <section v-if="combat.factors" v-show="showBreakdown" :id="`${id}-breakdown`"
      class="rate-breakdown" :aria-label="t('breakdown')">
      <h4>{{ t("breakdown") }}</h4>
      <p>{{ t("breakdownIntro", { rank: combat.factors.rewardRank }) }}</p>
      <dl>
        <div v-for="metric in [...readout.primary, ...readout.secondary]" :key="metric.label">
          <dt>{{ metric.label }}</dt>
          <dd v-for="(line, i) in metric.endpoints" :key="i">
            <small v-if="line.caption || metric.endpoints.length > 1">{{ metric.endpoints.length > 1 ? t(i ? "maximum" : "minimum") + " " : "" }}{{ line.caption }}</small>
            {{ line.expression }}<span v-if="line.limit">{{ t("limitNote", { note: line.limit }) }}</span>
            <strong> = {{ number(line.value) }}</strong>
          </dd>
        </div>
      </dl>
    </section>
    <details v-if="combat.damageConditions?.length" class="reward-slots">
      <summary>{{ t("conditionalDamage") }}</summary>
      <div class="mission-table-scroll"><table class="data-table mission-table">
        <thead><tr><th scope="col">{{ t("condition") }}</th><th scope="col">{{ t("basePhysical") }}</th><th scope="col">{{ t("baseElemental") }}</th></tr></thead>
        <tbody>
          <tr v-for="entry in combat.damageConditions" :key="entry.name">
            <th scope="row">{{ entry.name }}</th>
            <td>{{ rate(totals.physical[gradeIndex] * entry.physical) }}</td>
            <td>{{ rate(totals.element[gradeIndex] * entry.element) }}</td>
          </tr>
        </tbody>
      </table></div>
    </details>
    <details v-if="combat.incomingConditions?.length" class="reward-slots">
      <summary>{{ t("partDamage") }}</summary>
      <div class="mission-table-scroll"><table class="data-table mission-table">
        <thead><tr>
          <th scope="col">{{ t("hitCondition") }}</th>
          <th scope="col"><GameIcon name="Wp00" /><GameIcon name="Wp04" /> {{ t("severBlunt") }}</th>
          <th scope="col"><GameIcon name="Wp12" /> {{ t("shot") }}</th>
        </tr></thead>
        <tbody>
          <tr v-for="entry in combat.incomingConditions" :key="entry.name">
            <th scope="row">{{ entry.name }}</th>
            <td>{{ rate(totals.slash * entry.slash) }}</td>
            <td>{{ rate(totals.shot * entry.shot) }}</td>
          </tr>
        </tbody>
      </table></div>
    </details>
    <details v-if="combat.shells?.length" class="reward-slots">
      <summary>{{ t("projectileDamage") }}</summary>
      <div class="mission-table-scroll"><table class="data-table mission-table">
        <thead><tr><th scope="col">{{ t("projectile") }}</th><th scope="col">{{ t("emitter") }}</th><th scope="col">{{ t("physical") }}</th><th scope="col">{{ t("elemental") }}</th></tr></thead>
        <tbody>
          <template v-for="shell in combat.shells" :key="shell.id">
            <tr v-for="source in shell.sources" :key="source.name">
              <th scope="row">{{ shell.name }}</th><td>{{ source.name }}</td>
              <td>{{ rate(totals.physical[gradeIndex] * shell.attack * source.attack) }}</td>
              <td>{{ rate(totals.element[gradeIndex] * shell.attack * source.attack) }}</td>
            </tr>
            <tr>
              <th scope="row">{{ shell.name }}</th>
              <td>{{ t(shell.ignoreAction ? "ignoreEmitter" : shell.sources?.length ? "otherEmitter" : "actualEmitter") }}</td>
              <td>{{ rate(totals.physical[gradeIndex] * shell.attack) }}<small v-if="!shell.ignoreAction"> × {{ t("actionRate") }}</small></td>
              <td>{{ rate(totals.element[gradeIndex] * shell.attack) }}<small v-if="!shell.ignoreAction"> × {{ t("actionRate") }}</small></td>
            </tr>
          </template>
        </tbody>
      </table></div>
    </details>
    <section class="detail-subsection">
      <h4>{{ party.players === 1 ? t("initialSolo") : t("initialParty", { count: party.players }) }}</h4>
      <ul class="hp-grades" :aria-label="t('healthOdds')">
        <li v-for="entry in party.health" :key="entry.hp">
          <b>{{ number(entry.hp) }}</b><span>{{ number(entry.probability) }}%</span>
        </li>
      </ul>
    </section>
  </section>
</template>

<style scoped>
.mission-combat { margin-top: 20px; }
.mission-combat h4 { font-size: 15px; }
.combat-heading, .rate-help { display: flex; align-items: center; }
.combat-heading { gap: 4px; }
.rate-help {
  justify-content: center; width: 36px; height: 36px; padding: 0; border: 0;
  border-radius: 50%; background: transparent; color: var(--primary); cursor: pointer;
}
.rate-help span {
  display: grid; place-items: center; width: 18px; height: 18px; border: 1.5px solid currentColor;
  border-radius: 50%; font: 700 12px/1 var(--font);
}
.rate-help:hover, .rate-help[aria-expanded="true"] { background: var(--primary-container); }
.rate-help:focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; }
.rate-breakdown { margin-top: 12px; padding: 16px 20px; border-radius: var(--radius-small); background: var(--surface-hover); }
.rate-breakdown p { margin: 6px 0 12px; font-size: 13px; color: var(--on-surface-variant); }
.rate-breakdown dl > div { padding: 8px 0; border-top: 1px solid var(--outline-variant); }
.rate-breakdown dt { color: var(--on-surface); font-weight: 600; }
.rate-breakdown dd { line-height: 1.7; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.rate-breakdown small { display: block; color: var(--on-surface-variant); }
.rate-breakdown strong { color: var(--primary); white-space: nowrap; }
.rate-controls, .rate-field { display: flex; align-items: center; }
.rate-controls { flex-wrap: wrap; gap: 10px 12px; margin: 12px 0 16px; }
.rate-field { gap: 8px; max-width: 100%; min-width: 0; color: var(--on-surface-variant); font-size: 13px; }
.rate-field > label { flex: none; }
.action-field { max-width: min(100%, 16rem); }
.action-field .site-select { min-width: 0; max-width: 100%; }
.rate-readout { background: var(--surface-hover); border-radius: var(--radius-small); overflow: hidden; }
.rate-primary, .rate-secondary { display: grid; gap: 16px; padding: 16px 20px; }
.rate-primary { grid-template-columns: repeat(3,minmax(0,1fr)); background: var(--primary-container); color: var(--on-primary-container); }
.rate-primary dt { color: inherit; }
.rate-secondary { grid-template-columns: repeat(4,minmax(0,1fr)); }
.rate-readout dl dd { font: 14px/1.4 var(--mono); }
.rate-readout .rate-primary dd { font-size: clamp(16px, 2.1vw, 24px); }
@media (max-width: 620px) {
  .rate-controls .button-group { flex-basis: 100%; flex-wrap: wrap; row-gap: 4px; }
  .rate-controls { gap: 8px; }
  .rate-field { flex-wrap: wrap; gap: 4px; }
  .rate-primary, .rate-secondary { gap: 10px; padding: 12px; }
  .rate-secondary { grid-template-columns: repeat(2,minmax(0,1fr)); }
}
@media (max-width: 620px) {
  .rate-primary { grid-template-columns: 1fr; }
  .rate-primary > div { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 4px 8px; }
}
</style>
