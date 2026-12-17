import type { Armor, Decoration, Query, Slot } from "../types.ts";
import { levels } from "./decorations.ts";

// The search subtracts each piece's contributions from an outstanding vector:
// target skills, active defense/resistance minima, then slots >= each size.
export function constraints(query: Query, ids: string[], jewels: Decoration[], reserve: Slot[]) {
  const stats: ((piece: Armor) => number)[] = [];
  const minimum: number[] = [];
  if (query.minDefense > 0) {
    stats.push(a => a.defense);
    minimum.push(query.minDefense - (query.weapon.defense ?? 0));
  }
  const elements = query.minResistance.flatMap((n, i) => n > -999 ? [i] : []);
  if (elements.length > 1) {
    // A piece with high fire resistance can have negative water resistance.
    // The best combined sum can be far below the sum of the individual maxima.
    stats.push(a => elements.reduce((total, i) => total + a.resistance[i], 0));
    minimum.push(elements.reduce((total, i) => total + query.minResistance[i], 0));
  }
  for (const i of elements) {
    stats.push(a => a.resistance[i]);
    minimum.push(query.minResistance[i]);
  }
  const simple = jewels.every(d => d.type === "armor" && d.skills.length === 1 && d.skills[0].level === 1);
  const tiers = new Map<string, Slot>();
  for (const s of simple ? [...reserve, ...jewels] : reserve) tiers.set(s.type + s.level, s);
  const sizes = [...tiers.values()].sort((a, b) => b.level - a.level);
  const count = (slots: Slot[]) => sizes.map(s =>
    slots.filter(t => t.type === s.type && t.level >= s.level).length);
  const reserved = count(reserve);
  const stock = ids.map(id => jewels.filter(d => d.skills.some(s => s.id === id)));
  const capacity = stock.map((list, i) => list.reduce((sum, d) => sum +
    (query.inventory[d.id] ?? Infinity) * d.skills.filter(s => s.id === ids[i]).reduce((t, s) => t + s.level, 0), 0));
  const fixed = ids.flatMap((_, i) => Number.isFinite(capacity[i]) ? [i] : []);
  const slotStart = ids.length + stats.length;
  // With one point per armor jewel, all deficits whose lowest available
  // jewel needs tier L compete for the same slots >= L. Skills without a
  // jewel must come entirely from equipment (including set bonuses).
  const groups = sizes.map((tier, k) => ({
    index: slotStart + k,
    skills: simple && tier.type === "armor" ? stock.flatMap((list, i) =>
      list.every(d => d.level >= tier.level) ? [i] : []) : [],
  }));
  const intrinsic = stock.flatMap((list, i) => list.length ? [] : [i]);
  if (intrinsic.length > 1) groups.push({ index: -1, skills: intrinsic });
  const lower = (v: number[], demand: boolean) => {
    const out = v.slice(ids.length);
    for (const i of fixed) out.push(v[i] - (demand ? capacity[i] : 0));
    for (const { index, skills } of groups) {
      let n = index < 0 ? 0 : v[index];
      for (const i of skills) n += Math.max(0, v[i]);
      out.push(n);
    }
    return out;
  };
  function possible(left: number[], upper: number[]) {
    let j = 0;
    for (let i = ids.length; i < left.length; i++) if (left[i] > upper[j++]) return false;
    for (const i of fixed) if (left[i] - capacity[i] > upper[j++]) return false;
    for (const { index, skills } of groups) {
      let n = index < 0 ? 0 : left[index];
      for (const i of skills) n += Math.max(0, left[i]);
      if (n > upper[j++]) return false;
    }
    return true;
  }
  return {
    simple,
    piece: (a: Armor) => [...levels(ids, a.skills), ...stats.map(get => get(a)), ...count(a.slots)],
    goal: (need: number[], slots: Slot[]) =>
      [...need, ...minimum, ...count(slots).map((n, i) => reserved[i] - n)],
    demand: (v: number[]) => lower(v, true),
    supply: (v: number[]) => lower(v, false),
    possible,
  };
}
