import type { Armor, Build, Data, Decoration, Part, Query, SearchEvent, Slot } from "../types.ts";
import { charms, slotKey } from "./amulets.ts";
import { constraints } from "./bounds.ts";
import { jewelSolver, levels, place } from "./decorations.ts";
import { gpuFilter } from "./gpu.ts";

const parts: Part[] = ["HELM", "BODY", "ARM", "WAIST", "LEG"];

export interface Job {
  data: Data;
  query: Query;
  shard: number;
  shards: number;
}

interface Group {
  variants: Armor[];
  points: number[];
  supply: number[];
  score: number;
}

interface Base extends Pick<Build, "charm" | "source"> {
  goal: number[];
  slots: Slot[];
  jewels: Decoration[];
}

function candidates(data: Data, q: Query) {
  const excluded = new Set(q.excluded);
  const armor = data.armor.filter(a => !excluded.has(a.id) && a.rare >= q.minRare && a.rare <= q.maxRare
    && (!q.locks[a.part] || q.locks[a.part] === a.id));
  return q.upgrade ? armor.map(a => ({
    ...a, slots: a.upgradedSlots ?? a.slots, defense: a.upgradedDefense ?? a.defense,
  })) : armor;
}

function prepare(data: Data, query: Query, armor: Armor[]) {
  const { weapon, inventory, targets } = query;
  const wanted = new Set(targets.map(t => t.id));
  const jewels = data.decorations.filter(d => inventory[d.id] !== 0 && d.skills.some(s => wanted.has(s.id)));
  // Only solve weapon sockets early when their skills cannot be filled by
  // any armor choice, and armor cannot change the weapon socket budget.
  const weaponSkills = new Set(data.skills.filter(s => s.category === "WEAPON").map(s => s.id));
  for (const d of jewels) if (d.type === "weapon") for (const s of d.skills) weaponSkills.add(s.id);
  const separate = ![...armor, ...jewels.filter(d => d.type === "armor")].some(a =>
    a.skills.some(s => wanted.has(s.id) && weaponSkills.has(s.id)))
    && !armor.some(a => a.slots.some(s => s.type === "weapon"));
  const early = targets.filter(t => separate && weaponSkills.has(t.id));
  const late = targets.filter(t => !early.includes(t));
  const deferred = (s: Slot) => !separate || s.type === "armor";
  const ids = late.map(t => t.id);
  const weaponIds = early.map(t => t.id);
  const remaining = jewels.filter(deferred);
  const reserve = query.reserve.filter(deferred);
  const bounds = constraints(query, ids, remaining, reserve);
  const fill = jewelSolver(ids, remaining, reserve, inventory);
  const fillWeapon = jewelSolver(weaponIds, jewels.filter(d => !deferred(d)),
    query.reserve.filter(s => !deferred(s)), inventory);
  const cache = new Map<string, Decoration[] | null>();
  const unique = new Map<string, Base>();
  for (const { charm, source } of charms(data, query, wanted)) {
    const skills = [...weapon.skills, ...(charm?.skills ?? [])];
    const allSlots = [...weapon.slots, ...(charm?.slots ?? [])];
    const sockets = allSlots.filter(s => !deferred(s));
    const deficit = levels(weaponIds, skills).map((n, i) => Math.max(0, early[i].level - n));
    const key = deficit.join(",") + "|" + slotKey(sockets);
    if (!cache.has(key)) cache.set(key, fillWeapon(deficit, sockets));
    const placed = cache.get(key);
    if (!placed) continue;
    const slots = allSlots.filter(deferred);
    const need = levels(ids, skills).map((n, i) => Math.max(0, late[i].level - n));
    const signature = need.join(",") + "|" + slotKey(slots);
    if (!unique.has(signature)) unique.set(signature, {
      charm, source, slots, jewels: placed, goal: bounds.goal(need, slots),
    });
  }
  const score = (b: Base) => b.goal.slice(0, ids.length).reduce((a, n) => a + n, 0) - b.slots.length;
  const ordered = [...unique.values()].sort((a, b) =>
    Number(b.source === "owned") - Number(a.source === "owned") || score(a) - score(b)
    || b.slots.reduce((n, s) => n + s.level, 0) - a.slots.reduce((n, s) => n + s.level, 0));
  const bases: Base[] = [];
  for (const base of ordered) {
    // We emit one solution per armor tuple. In the single-point case goal
    // includes *every* relevant socket threshold. An earlier option needing
    // no more of any resource already covers every tuple this one can solve.
    if (bounds.simple && bases.some(b => b.goal.every((n, i) => n <= base.goal[i]))) continue;
    bases.push(base);
  }
  return { ids, bounds, fill, bases };
}

function groupArmor(armor: Armor[], bounds: ReturnType<typeof constraints>, skills: number) {
  return parts.map((part, index) => {
    const groups = new Map<string, Group>();
    for (const a of armor) {
      if (a.part !== part) continue;
      const points = bounds.piece(a);
      // Only unconstrained stats and irrelevant skills may differ between
      // variants. The original pieces remain available for display.
      const key = points.join(",") + "|" + slotKey(a.slots);
      const group = groups.get(key);
      if (group) group.variants.push(a);
      else {
        const score = points.slice(0, skills).reduce((n, s) => n + s * 4, 0)
          + a.slots.reduce((n, s) => n + s.level, 0);
        groups.set(key, { points, supply: bounds.supply(points), variants: [a], score });
      }
    }
    const items = [...groups.values()];
    for (const g of items) g.variants.sort((a, b) => b.defense - a.defense);
    items.sort((a, b) => b.score - a.score || b.variants[0].defense - a.variants[0].defense);
    return { index, items };
  }).sort((a, b) => b.items.length - a.items.length);
}

function assemble(query: Query, armor: Armor[], base: Base, jewels: Decoration[]): Build {
  const { weapon, reserve } = query;
  const { source, charm } = base;
  const equipment = [weapon, ...armor, ...(charm ? [charm] : [])];
  const decorations = [...base.jewels, ...jewels];
  const skills = new Map<string, number>();
  for (const piece of [...equipment, ...decorations]) {
    for (const { id, level } of piece.skills) skills.set(id, (skills.get(id) ?? 0) + level);
  }
  return {
    armor: armor.map(a => a.id), charm, source,
    ...place(equipment.map(p => p.slots), decorations, reserve),
    skills: [...skills].map(([id, level]) => ({ id, level })),
    defense: armor.reduce((n, a) => n + a.defense, weapon.defense ?? 0),
    resistance: query.minResistance.map((_, i) => armor.reduce((n, a) => n + a.resistance[i], 0)),
  };
}

export async function search({ data, query, shard, shards }: Job, emit: (event: SearchEvent) => void) {
  const seen = new Set<string>();
  const batch: Build[] = [];
  let checked = 0;
  let last = performance.now();
  let gpu = false;
  function progress() {
    emit({
      type: "progress", checked, engine: gpu ? "gpu" : "cpu",
      fallback: query.engine === "gpu" && !gpu,
    });
    if (batch.length) emit({ type: "results", builds: batch.splice(0) });
  }
  if (query.engine !== "gpu") progress();
  const armor = candidates(data, query);
  const { ids, bounds, fill, bases } = prepare(data, query, armor);

  // Integral outfits are separate search spaces. No individual part of one
  // may enter the ordinary mixed space, including through a lock.
  const outfits = new Map<string, Armor[]>();
  for (const a of armor) {
    const key = a.oneSet ? a.series : "";
    if (!outfits.has(key)) outfits.set(key, []);
    outfits.get(key)!.push(a);
  }
  const spaces = [];
  for (const outfit of outfits.values()) {
    if (!bases.length) break;
    const sets = groupArmor(outfit, bounds, ids.length);
    sets[0].items = sets[0].items.filter((_, i) => i % shards === shard);
    if (sets.some(s => !s.items.length)) continue;
    const suffix: number[][] = [];
    suffix[sets.length] = sets[0].items[0].supply.map(() => 0);
    for (let depth = sets.length - 1; depth >= 0; depth--) {
      const items = sets[depth].items;
      suffix[depth] = suffix[depth + 1].map((n, i) => n + Math.max(...items.map(g => g.supply[i])));
    }
    const viable = bases.filter(b => bounds.possible(b.goal, suffix[0]));
    if (!viable.length) continue;
    const mask = query.engine === "gpu" && !outfit[0].oneSet
      ? await gpuFilter(viable.map(b => bounds.demand(b.goal).map((n, i) => n - suffix[2][i])),
        sets[0].items.map(g => g.supply), sets[1].items.map(g => g.supply))
      : null;
    if (mask) gpu = true;
    spaces.push({ sets, suffix, mask, rows: new Map(viable.map((base, i) => [base, i])) });
  }
  if (query.engine === "gpu") progress();

  // Respect owned-charm priority across both mixed and full outfits.
  const selected: Group[] = [];
  const chosen: Armor[] = [];
  for (const base of bases) {
    if (seen.size >= query.limit) break;
    for (const { sets, suffix, mask, rows } of spaces) {
      const b = rows.get(base);
      if (b === undefined || seen.size >= query.limit) continue;
      const failed = new Set<string>();
      const slots = base.slots.slice();
      const left = base.goal.slice();
      let diversify = sets[0].items.length > 1 && query.limit > 1;

      function expand(part: number, jewels: Decoration[]) {
        if (part === parts.length) {
          const key = chosen.map(a => a.id).join("|");
          if (!seen.has(key)) {
            seen.add(key);
            batch.push(assemble(query, chosen, base, jewels));
            if (seen.size === 1 || batch.length === 12) progress();
          }
          return;
        }
        for (const variant of selected[part].variants) {
          chosen[part] = variant;
          expand(part + 1, jewels);
          if (diversify || seen.size >= query.limit) break;
        }
      }

      function visit(depth: number, row: number): boolean {
        if (depth === sets.length) {
          const jewels = fill(left.slice(0, ids.length), slots);
          if (!jewels) return false;
          expand(0, jewels);
          return true;
        }
        const key = depth >= 2 ? depth + ":" + left.join(",") + (bounds.simple ? "" : "/" + slotKey(slots)) : "";
        if (key && failed.has(key)) return false;
        const { index, items } = sets[depth];
        let found = false;
        for (let i = 0; i < items.length; i++) {
          if (mask && depth === 1 && mask[row * items.length + i]) continue;
          checked++;
          if (!(checked % 4096) && performance.now() - last > 100) {
            last = performance.now();
            progress();
          }
          const item = items[i];
          for (let j = 0; j < left.length; j++) left[j] -= item.points[j];
          if (bounds.possible(left, suffix[depth + 1])) {
            selected[index] = item;
            const length = slots.length;
            slots.push(...item.variants[0].slots);
            if (visit(depth + 1, depth === 0 ? row * items.length + i : row)) found = true;
            slots.length = length;
          }
          for (let j = 0; j < left.length; j++) left[j] += item.points[j];
          if (seen.size >= query.limit) return true;
          if (diversify && found && depth > 0) break;
        }
        if (!found && key && failed.size < 20000) failed.add(key);
        return found;
      }

      // First take one witness per root branch, then fill any remaining
      // space with alternatives, including equivalent armor variants.
      if (visit(0, b) && diversify && seen.size < query.limit) {
        diversify = false;
        visit(0, b);
      }
    }
  }
  progress();
  emit({ type: "done", checked, limited: seen.size >= query.limit });
}
