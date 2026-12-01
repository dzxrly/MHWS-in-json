/* Evaluate only SDK-declared JSON operations. Missing input stays unknown. */
import { DEFAULT_LOCALE, monsterTranslator, type MonsterTranslator } from "../../i18n/index.ts";
import type { Comparison, Condition, InputField, Inputs, InputValue, NodeUpdates, PlayerEntry, PlayerState, PlayerStep, PlayerView, PlayerVisit, Scalar } from "./types";

export function compare(value: InputValue | null | undefined, operator: Comparison, expected: Scalar): boolean | null {
  if (value === undefined || value === null) return null;
  if (typeof value !== "object") {
    if (typeof value !== typeof expected || (typeof value === "number" && !Number.isFinite(value))) return null;
    switch (operator) {
      case "eq": return value === expected;
      case "ne": return value !== expected;
      case "lt": return value < expected;
      case "le": return value <= expected;
      case "gt": return value > expected;
      case "ge": return value >= expected;
      default: return null;
    }
  }
  if (typeof expected !== "number" || !Number.isFinite(value.min) || (value.max !== null && !Number.isFinite(value.max))) return null;
  const low = value.min, high = value.max === null ? Infinity : value.max;
  if (high < low || (high === low && !(value.minClosed && value.maxClosed))) return null;
  const lowAbove = low > expected || (low === expected && !value.minClosed);
  const highBelow = high < expected || (high === expected && !value.maxClosed);
  switch (operator) {
    case "lt": return highBelow ? true : low >= expected ? false : null;
    case "le": return high <= expected ? true : lowAbove ? false : null;
    case "gt": return lowAbove ? true : high <= expected ? false : null;
    case "ge": return low >= expected ? true : highBelow ? false : null;
    case "eq": return low === high && low === expected ? true : lowAbove || highBelow ? false : null;
    case "ne": { const same = compare(value, "eq", expected); return same === null ? null : !same; }
    default: return null;
  }
}
function isHistoryInteger(value: InputValue | null | undefined): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= -2147483648 && value <= 4294967295;
}

export function evaluate(expression: Condition | undefined, inputs: Inputs): boolean | null {
  if (!expression) return null;
  if (expression.op === "table_history_interval") {
    const values = [expression.drawKey, expression.maxKey, expression.minKey].map(key => inputs[key]);
    if (!values.every(isHistoryInteger)) return null;
    const [draw, maximum, minimum] = [values[0] >>> 0, values[1] | 0, values[2] | 0];
    const remainder = draw % expression.modulus;
    const effective = minimum < remainder && remainder < maximum ? (maximum >>> 0) % expression.modulus : remainder;
    return effective <= expression.threshold;
  }
  if (expression.op === "compare") return compare(inputs[expression.key], expression.operator, expression.value);
  if (expression.op === "not") { const value = evaluate(expression.item, inputs); return value === null ? null : !value; }
  if (expression.op === "all" || expression.op === "any") {
    const values = expression.items.map(item => evaluate(item, inputs));
    if (expression.op === "all") return values.includes(false) ? false : values.includes(null) ? null : true;
    return values.includes(true) ? true : values.includes(null) ? null : false;
  }
  return null;
}
export function initial(view: PlayerView, entry: Pick<PlayerEntry, "id">, values: Inputs): PlayerState {
  return { key: entry.id, stack: [], inputs: { ...view.scenario.inputs, ...values }, seen: [], afterAction: false, assumptions: {} };
}
function restrict(expression: Condition, truth: boolean, inputs: Inputs, fields: Record<string, InputField>): Inputs {
  const result = { ...inputs };
  if (expression.op === "not") return restrict(expression.item, !truth, inputs, fields);
  if (expression.op === "all" || expression.op === "any") {
    const every = expression.op === "all" ? truth : !truth;
    const candidates = every ? expression.items : expression.items.filter(item => evaluate(item, inputs) === null);
    if (!every && (candidates.length !== 1 || expression.items.some(item => evaluate(item, inputs) === truth))) return result;
    let values = result;
    for (const item of candidates) values = restrict(item, truth, values, fields);
    return values;
  }
  if (expression.op !== "compare") return result;
  const { key, value } = expression;
  const opposites: Record<Comparison, Comparison> = { lt: "ge", le: "gt", gt: "le", ge: "lt", eq: "ne", ne: "eq" };
  const operator = truth ? expression.operator : opposites[expression.operator];
  if (operator === "eq") { result[key] = value; return result; }
  if (typeof value === "boolean" && operator === "ne") { result[key] = !value; return result; }
  const field = fields[key];
  const bounds = field?.numericRange ?? (field?.number && field.min !== undefined && field.max !== undefined
    ? { min: field.min, max: field.max }
    : null);
  const current = result[key] ?? (bounds ? { min: bounds.min, max: bounds.max, minClosed: true, maxClosed: true } : null);
  if (typeof value !== "number" || !current || typeof current !== "object") return result;
  const domain = { ...current };
  if (["lt", "le"].includes(operator) && (domain.max === null || value <= domain.max)) {
    domain.maxClosed = operator === "le" && (domain.max === null || value < domain.max || domain.maxClosed);
    domain.max = value;
  }
  if (["gt", "ge"].includes(operator) && value >= domain.min) {
    domain.minClosed = operator === "ge" && (value > domain.min || domain.minClosed);
    domain.min = value;
  }
  result[key] = domain; return result;
}
// Standing scenario assumptions survive an action; snapshot inputs do not.
function standing(view: PlayerView, inputs: Inputs): Inputs {
  const keys = [...(view.scenario?.persistent || []), ...(view.persistentState || [])];
  return Object.fromEntries(keys.filter(key => key in inputs).map(key => [key, inputs[key]]));
}
export function applyUpdates(node: NodeUpdates, supplied: Inputs): Inputs {
  const inputs = { ...supplied };
  const update = node.variableUpdate;
  if (update) {
    const key = `${update.kind === "float" ? "float" : update.kind === "bool" ? "variable" : "timer"}:${update.variable}`;
    const guard = node.updateGuard ? evaluate(node.updateGuard, supplied) : true;
    if (guard === false) { /* Native null-work guard leaves the value untouched. */ }
    else if (guard === null || update.definitionStatus !== "bound") delete inputs[key];
    else if (!update.readOnly) {
      if (update.kind === "bool") inputs[key] = update.value;
      else if (update.kind === "timer") {
        if (update.operation === "activate" || update.operation === "assign") {
          const value = update.operation === "activate" ? update.default : update.value;
          inputs[key] = value !== undefined && value <= 0;
        }
      } else {
        const value = inputs[key];
        const calculate = (old: number) => Math.max(update.min, Math.min(update.max,
          update.operation === "assign" ? Math.fround(update.value) : Math.fround(Math.fround(old) + (update.operation === "add" ? 1 : -1) * Math.fround(update.value))));
        if (update.operation === "assign") inputs[key] = calculate(0);
        else if (typeof value === "number" && Number.isFinite(value)) inputs[key] = calculate(value);
        else if (value && typeof value === "object" && Number.isFinite(value.min) && (value.max === null || Number.isFinite(value.max))) {
          inputs[key] = { min: calculate(value.min), max: calculate(value.max === null ? Infinity : value.max), minClosed: true, maxClosed: true };
        } else delete inputs[key];
      }
    }
  }
  for (const [key, value] of Object.entries(node.stateUpdates || {})) {
    if (value === null) delete inputs[key]; else inputs[key] = value;
  }
  for (const update of node.fieldUpdates || []) {
    if (update.sourceKey in inputs) inputs[update.key] = inputs[update.sourceKey];
    else delete inputs[update.key];
  }
  return inputs;
}
function usesChangedInput(expression: Condition, changed: Set<string>): boolean {
  if (expression.op === "compare") return changed.has(expression.key) || (expression.otherKey !== undefined && changed.has(expression.otherKey));
  if (expression.op === "table_history_interval") return [expression.drawKey, expression.maxKey, expression.minKey].some(key => changed.has(key));
  if (expression.op === "not") return usesChangedInput(expression.item, changed);
  return (expression.op === "all" || expression.op === "any") && expression.items.some(item => usesChangedInput(item, changed));
}
function hasUnknown(expression: Condition): boolean {
  if (expression.op === "unknown") return true;
  if (expression.op === "not") return hasUnknown(expression.item);
  return (expression.op === "all" || expression.op === "any") && expression.items.some(hasUnknown);
}

type Assumption = [Condition, [string, PlayerState["stack"]] | null];

export function step(view: PlayerView, supplied: PlayerState, t: MonsterTranslator = monsterTranslator(DEFAULT_LOCALE)): PlayerStep {
  let state = { ...supplied, stack: supplied.stack.slice(), seen: supplied.seen.slice(), assumptions: { ...supplied.assumptions } };
  const via: PlayerVisit[] = [];
  const next = (key: string, extras: Partial<PlayerState> = {}): PlayerState => ({ ...state, key, ...extras });
  for (let count = 0; count < 128; count++) {
    const node = view.nodes[state.key];
    if (!node) return { title: t("missingContinuation"), kind: "unknown", children: [], sourceRef: state.key };
    const signature = JSON.stringify([state.key, state.stack, state.afterAction, state.inputs]);
    if (state.seen.includes(signature)) return { title: t("previousCheck"), kind: "loop", sourceRef: node.sourceRef, children: [] };
    state.seen.push(signature);
    if (node.kind === "call") {
      via.push({ sourceRef: node.sourceRef, kind: "call" });
      state = next(node.target, { stack: [...state.stack, { key: node.resume, resultKey: node.resultKey }] });
      continue;
    }
    if (node.kind === "return" && state.stack.length) {
      via.push({ sourceRef: node.sourceRef, kind: "return" });
      const position = state.stack[state.stack.length - 1], stack = state.stack.slice(0, -1);
      state = next(position.key, { stack });
      continue;
    }
    if (node.kind === "mutation" && node.next && !node.dispatch && !node.dynamicAction) {
      via.push({ sourceRef: node.sourceRef, kind: "mutation", title: node.title, invalidateSnapshot: node.invalidateSnapshot });
      const inputs = applyUpdates(node, state.inputs);
      const changed = new Set([...Object.keys(inputs), ...Object.keys(state.inputs)].filter(key => JSON.stringify(inputs[key]) !== JSON.stringify(state.inputs[key])));
      const stable = Object.fromEntries(Object.entries(state.assumptions).filter(([token]) => {
        const [expression, scope] = JSON.parse(token) as Assumption;
        return scope === null && !usesChangedInput(expression, changed);
      }));
      state = next(node.next, node.invalidateSnapshot ? { inputs: standing(view, inputs), assumptions: {}, afterAction: true } : { inputs, assumptions: stable });
      continue;
    }
    if (node.kind === "condition" && node.presentation?.compact) {
      // A settled internal check is not a branch point: pass through it.
      const settled = evaluate(node.condition, state.inputs);
      if (settled !== null) {
        via.push({ sourceRef: node.sourceRef, kind: "check", title: node.checks || node.title, truth: settled });
        state = next(node[settled ? "true" : "false"]);
        continue;
      }
    }
    const record: PlayerStep = { ...node, key: state.key, afterAction: state.afterAction, via, children: [] };
    if (node.kind === "condition") {
      const truth = evaluate(node.condition, state.inputs);
      record.truth = truth;
      // Repeated tests of the same expression in one snapshot must agree.
      const assumption: Assumption = [node.condition, hasUnknown(node.condition) ? [node.sourceRef, state.stack] : null];
      const token = JSON.stringify(assumption);
      for (const [branch, value] of [["true", true], ["false", false]] as const) {
        if (truth !== null && truth !== value) continue;
        if (state.assumptions[token] !== undefined && state.assumptions[token] !== value) continue;
        let label = node.presentation?.[value ? "trueLabel" : "falseLabel"] ?? t(value ? "satisfied" : "unsatisfied");
        if (!value && state.afterAction && node.presentation?.snapshotGuard) label += t("snapshot");
        const inputs = restrict(node.condition, value, state.inputs, view.inputs || {});
        if (Object.entries(state.assumptions).some(([previous, expected]) => {
          const [condition] = JSON.parse(previous) as Assumption;
          const actual = evaluate(condition, inputs);
          return actual !== null && actual !== expected;
        })) continue;
        record.children.push({ label, role: branch, state: next(node[branch], { inputs, assumptions: { ...state.assumptions, [token]: value } }) });
      }
    } else if (node.kind === "weighted_random") {
      record.children = node.candidates.map(candidate => ({
        label: t("weight", candidate.weight) + (candidate.filteringUnknown ? t("maybeExcluded") : ""),
        slot: candidate.id, state: next(candidate.target),
      }));
      if (node.fallback && node.candidates.some(c => c.filteringUnknown)) record.children.push({ label: t("allExcluded"), state: next(node.fallback) });
      if (!node.candidates.length && node.fallback) record.children.push({ label: t("noCandidates"), state: next(node.fallback) });
    } else if (node.kind === "action") {
      record.children.push({ label: t("afterAction"), role: "resume", state: next(node.resume, { inputs: standing(view, state.inputs), assumptions: {}, afterAction: true }) });
    } else if (node.kind === "mutation" || node.kind === "unknown") {
      const extras = node.invalidateSnapshot ? { inputs: standing(view, state.inputs), assumptions: {}, afterAction: true } : {};
      if (node.next) record.children.push({ label: t(node.continuationKind === "normal_return" ? "normalReturn" : node.invalidateSnapshot ? "nextChanged" : "next"), state: next(node.next, extras) });
      if (node.resume) record.children.push({ label: t("unidentifiedAction"), role: "resume", state: next(node.resume, { inputs: standing(view, state.inputs), assumptions: {}, afterAction: true }) });
      if (node.dispatch) record.children.push({ label: t("possibleSwitch"), state: next(node.dispatch, { inputs: standing(view, state.inputs), assumptions: {}, afterAction: true, stack: [] }) });
    }
    return record;
  }
  return { title: t("callDepth"), kind: "unknown", sourceRef: state.key, children: [] };
}
