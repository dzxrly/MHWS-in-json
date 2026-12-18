import type { Build, Data, Grant, Pattern, Piece, Query, Slot } from "../types.ts";

export function charmKey(charm: Piece) {
  return JSON.stringify([charm.id, charm.skills.map(g => [g.id, g.level]).sort(), charm.slots.map(s => [s.type, s.level]).sort()]);
}

export function slotKey(slots: Slot[]): string {
  return slots.map(s => s.type + s.level).sort().join(",");
}

// Keep every assignment of the chosen skills to draws in the same layout.
// A repeated pool contributes one draw per occurrence, in any skill order.
function remainingPools(data: Data, layout: Pick<Pattern, "id" | "rare" | "slots">, count: number, chosen: Grant[]):
  number[][] | "type" | "slots" | "duplicate" | "skill" {
  const types = data.patterns.filter(p => p.id === layout.id && p.rare === layout.rare);
  if (!types.length) return "type";
  const slots = slotKey(layout.slots);
  const patterns = types.filter(p => slotKey(p.slots) === slots);
  if (!patterns.length) return "slots";
  if (new Set(chosen.map(s => s.id)).size !== chosen.length) return "duplicate";

  const choices = chosen.map(skill => Object.keys(data.pools).filter(pool =>
    data.pools[pool].some(s => s.id === skill.id && s.level === skill.level),
  ).map(Number));
  if (choices.some(pools => !pools.length)) return "skill";
  let remaining = patterns.filter(p => p.pools.length === count).map(p => p.pools);
  for (const choice of choices) {
    remaining = remaining.flatMap(pools => pools.flatMap((pool, i) =>
      pools.indexOf(pool) === i && choice.includes(pool) ? [pools.toSpliced(i, 1)] : []));
  }
  return remaining;
}

export function validateCharm(data: Data, charm: Piece): "ok" | "type" | "slots" | "duplicate" | "skill" | "combination" {
  const remaining = remainingPools(data, charm, charm.skills.length, charm.skills);
  if (typeof remaining === "string") return remaining;
  return remaining.length ? "ok" : "combination";
}

// Stop at the first completion with distinct IDs, even for overlapping pools.
function canFill(data: Data, pools: number[], used: Set<string>, index = 0): boolean {
  if (index === pools.length) return true;
  return data.pools[pools[index]].some(({ id }) => {
    if (used.has(id)) return false;
    used.add(id);
    const filled = canFill(data, pools, used, index + 1);
    used.delete(id);
    return filled;
  });
}

export function canCompleteCharm(data: Data, layout: Pattern, chosen: Grant[]): boolean {
  const remaining = remainingPools(data, layout, layout.pools.length, chosen);
  const used = new Set(chosen.map(g => g.id));
  return Array.isArray(remaining) && remaining.some(pools => canFill(data, pools, used));
}

export function charmSkillOptions(data: Data, layout: Pattern, others: Grant[]): Map<string, number[]> {
  const options = new Map<string, number[]>();
  const remaining = remainingPools(data, layout, layout.pools.length, others);
  if (typeof remaining === "string") return options;
  const used = new Set(others.map(g => g.id));
  for (const pools of remaining) {
    for (const pool of new Set(pools)) {
      const rest = pools.toSpliced(pools.indexOf(pool), 1);
      for (const { id, level } of data.pools[pool]) {
        if (used.has(id) || options.get(id)?.includes(level)) continue;
        used.add(id);
        if (canFill(data, rest, used)) {
          const levels = options.get(id);
          if (levels) levels.push(level);
          else options.set(id, [level]);
        }
        used.delete(id);
      }
    }
  }
  for (const levels of options.values()) levels.sort((a, b) => a - b);
  return options;
}

export function canSaveCustomCharm(data: Data, charm: Piece): boolean {
  if (!charm || charm.defense != null || !Array.isArray(charm.slots) || !Array.isArray(charm.skills) ||
    !data.patterns.some(p => p.id === charm.id && p.rare === charm.rare) ||
    charm.slots.length + charm.skills.length === 0 ||
    charm.slots.length > Math.max(...data.patterns.map(p => p.slots.length)) ||
    charm.skills.length > Math.max(...data.patterns.map(p => p.pools.length))) return false;
  return charm.slots.every(s => (s?.type === "weapon" || s?.type === "armor") &&
    data.decorations.some(d => d.type === s.type && d.level === s.level)) &&
    charm.skills.every(g => Number.isInteger(g?.level) && g.level >= 1 &&
      data.skills.some(s => s.id === g.id && g.level <= Math.max(...s.levels))) &&
    new Set(charm.skills.map(g => g.id)).size === charm.skills.length;
}

export function validStoredCharm(data: Data, charm: Piece, allowOffPool: boolean): boolean {
  if (!canSaveCustomCharm(data, charm)) return false;
  return validateCharm(data, charm) === "ok"
    ? charm.offPool === undefined
    : allowOffPool && charm.offPool === true;
}

type Choice = Pick<Build, "source" | "charm">;

export function charms(data: Data, query: Query, targets: Set<string>): Choice[] {
  if (query.mode === "none") return [{ charm: null, source: "none" }];
  const result = new Map<string, Choice>();
  function add(charm: Piece, source: Build["source"]) {
    const skills = charm.skills.filter(s => targets.has(s.id)).map(s => s.id + ":" + s.level).sort();
    const key = slotKey(charm.slots) + "|" + skills.join(",");
    if (!result.has(key)) result.set(key, { charm, source });
  }
  const selected = query.mode === "owned" ? new Set(query.selected) : null;
  if (query.mode !== "fixed") {
    for (const charm of query.owned) {
      if (selected && !selected.has(charmKey(charm))) continue;
      if (validStoredCharm(data, charm, query.mode === "owned")) add(charm, "owned");
    }
  }
  for (const charm of data.charms) {
    if (selected && (!selected.has(charm.id) || !query.ownedFixed.includes(charm.id))) continue;
    if (!query.excluded.includes(charm.id)) add(charm, "fixed");
  }
  if (query.mode === "all") {
    // For n draws at most n-1 other IDs can be occupied. Any n distinct
    // non-target IDs per pool suffice to complete a legal representative.
    const width = Math.max(...data.patterns.map(p => p.pools.length));
    const pools = new Map<number, Grant[]>();
    for (const [id, entries] of Object.entries(data.pools)) {
      const filler = new Set<string>();
      pools.set(Number(id), entries.filter(s => {
        if (targets.has(s.id)) return true;
        if (filler.size >= width || filler.has(s.id)) return false;
        filler.add(s.id);
        return true;
      }));
    }
    for (const { id, rare, slots, pools: draws } of data.patterns) {
      const skills: Grant[] = [];
      function draw() {
        if (skills.length === draws.length) {
          add({ id, rare, slots, skills: skills.slice() }, "theory");
          return;
        }
        for (const skill of pools.get(draws[skills.length])!) {
          if (skills.some(s => s.id === skill.id)) continue;
          skills.push(skill);
          draw();
          skills.pop();
        }
      }
      draw();
    }
  }
  return [...result.values()];
}
