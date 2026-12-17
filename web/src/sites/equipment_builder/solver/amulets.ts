import type { Build, Data, Grant, Piece, Query, Slot } from "../types.ts";

export function charmKey(charm: Piece) {
  return JSON.stringify([charm.id, charm.skills.map(g => [g.id, g.level]).sort(), charm.slots.map(s => [s.type, s.level]).sort()]);
}

export function slotKey(slots: Slot[]): string {
  return slots.map(s => s.type + s.level).sort().join(",");
}

export function validateCharm(data: Data, charm: Piece): "ok" | "type" | "slots" | "duplicate" | "skill" | "combination" {
  const types = data.patterns.filter(p => p.id === charm.id && p.rare === charm.rare);
  if (!types.length) return "type";
  const slots = slotKey(charm.slots);
  const patterns = types.filter(p => slotKey(p.slots) === slots);
  if (!patterns.length) return "slots";
  if (new Set(charm.skills.map(s => s.id)).size !== charm.skills.length) return "duplicate";

  // A skill can occur in more than one pool. Match pool occurrences, including repeated ones.
  const choices = charm.skills.map(skill => Object.keys(data.pools).filter(pool =>
    data.pools[pool].some(s => s.id === skill.id && s.level === skill.level),
  ).map(Number));
  if (choices.some(pools => !pools.length)) return "skill";
  function matches(pools: number[], index: number): boolean {
    if (!pools.length) return true;
    return pools.some((pool, i) => choices[index].includes(pool)
      && matches(pools.toSpliced(i, 1), index + 1));
  }
  return patterns.some(p => p.pools.length === choices.length && matches(p.pools, 0)) ? "ok" : "combination";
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
      if (validateCharm(data, charm) === "ok") add(charm, "owned");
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
