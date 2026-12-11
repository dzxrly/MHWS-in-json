import type { CombatAction, CombatParty, CombatState, TargetCombat } from "./catalog";
import type { Translator } from "../../i18n";
import { rate } from "./format";
import { formatNumber } from "../../composables/numbers";

export const stateText = {
  normal: "combatNormal",
  angry: "combatAngry",
  angrySuper: "combatAngrySuper",
  tired: "combatTired",
} as const satisfies Record<CombatState, Parameters<Translator<"missions">>[0]>;

interface Calculation {
  value: number;
  expression: string;
  caption?: string;
  limit?: string;
}

function product(terms: [string, number][]) {
  return terms.map(([name, value]) => `${name} ${formatNumber(value)}`).join(" × ");
}

// Keep the calculation that produced each endpoint alongside its displayed value.
function metric(label: string, candidates: Calculation[]) {
  const sorted = candidates.sort((a, b) => a.value - b.value);
  const low = sorted[0], high = sorted[sorted.length - 1];
  const endpoints = rate(low.value) === rate(high.value) ? [low] : [low, high];
  return { label, endpoints, display: endpoints.map(line => rate(line.value)).join(" – ") };
}

export function combatReadout(combat: TargetCombat, party: CombatParty, state: CombatState, gradeIndex: number,
  actions: (CombatAction | undefined)[], phase: string, t: Translator<"missions">) {
  const totals = party.states[state] ?? party.states.normal;
  const factors = combat.factors;
  const current = factors?.states[state] ?? factors?.states.normal;
  const baseForm = t(({ NONE: "standardForm", NORMAL: "tempered", KING: "archTempered" } as const)[factors?.form ?? "NONE"]);
  const form = factors?.hard ? t("hardForm", { form: baseForm }) : baseForm;
  const condition = t("stateForRank", { rank: t(factors?.rankKey === "master" ? "masterRank" : factors?.rankKey === "high" ? "highRank" : "lowRank"), state: t(stateText[state]) });
  const count = t("partyScaling", { count: party.players });
  const phaseRate = combat.phases?.[phase] ?? 1;
  const motion = metric(t("baselineSpeed"), actions.map(action => {
    const raw = (action?.speed[state] ?? totals.speed) * phaseRate;
    const bounds = combat.speedBounds;
    const value = bounds ? Math.min(bounds[1], Math.max(bounds[0], raw)) : raw;
    const overrideState = state === "angrySuper" ? "angry" : state;
    const override = overrideState === "normal" ? undefined : action?.motionOverrides?.[overrideState];
    const terms: [string, number][] = [];
    if (factors && current) {
      terms.push([form, factors.formSpeed],
        [override == null ? condition : t("stateOverride", { state: t(stateText[overrideState]) }), override ?? current.motion],
        [t("actionSpeed"), action?.speedRate ?? 1]);
      if (phase) terms.push([phase, phaseRate]);
    }
    return { caption: action?.name ?? t("defaultAction"), value, expression: product(terms),
      limit: raw === value ? undefined : t(raw > value ? "upperLimit" : "lowerLimit", { value: formatNumber(raw) }) };
  }));
  function attack(channel: "physical" | "element") {
    return metric(t(channel === "physical" ? "outgoingPhysical" : "outgoingElemental"), actions.map(action => {
      const terms: [string, number][] = [];
      if (factors && current) {
        terms.push([t("questAttack"), factors.questAttack], [count, party.scaling.attack],
          [t("attackGrade"), combat.grades[gradeIndex].rate],
          [form, channel === "physical" ? current.formPhysical : current.formElement],
          [state === "angrySuper" ? t("enragedAttack") : condition, current.attack]);
        if (channel === "physical" && current.speciesPhysical != null) terms.push([t("frenziedAttack"), current.speciesPhysical]);
        terms.push([t("actionAttack"), action?.attack ?? 1]);
      }
      return { value: totals[channel][gradeIndex] * (action?.attack ?? 1),
        caption: action?.name ?? t("defaultAction"), expression: product(terms) };
    }));
  }
  function incoming(channel: "slash" | "shot") {
    return metric(t(channel === "slash" ? "incomingSlash" : "incomingShot"), [{
      value: totals[channel],
      expression: factors && current ? product([
        [t("questReceived"), channel === "slash" ? factors.questSlash : factors.questShot],
        [count, party.scaling.damage], [t("stateReceived", { state: t(stateText[state]) }), current.received],
      ]) : "",
    }]);
  }
  const secondary = [
    metric(t("relativeHealth"), [{ value: party.hp, expression: product([[t("soloBaseline"), 1], [count, party.hp]]) }]),
    metric(t("partDurability"), [{ value: party.parts, expression: factors
      ? product([[t("questDurability"), factors.questParts], [count, party.scaling.parts], [form, factors.formParts]]) : "" }]),
    incoming("slash"), incoming("shot"),
  ];
  if (combat.sizes?.some(size => size !== 100)) {
    secondary.push(metric(t("navigationSize"), combat.sizes.map(size => ({
      value: 100 / size, expression: t("sizeFormula", { size: formatNumber(size) }),
    }))));
  }
  return { primary: [motion, attack("physical"), attack("element")], secondary };
}
