import type { Build, Decoration, Grant, Query, Slot } from "../types.ts";

export function levels(ids: string[], skills: Grant[]): number[] {
  const points = ids.map(() => 0);
  for (const skill of skills) {
    const i = ids.indexOf(skill.id);
    if (i >= 0) points[i] += skill.level;
  }
  return points;
}

function fits(slot: Slot, item: Slot) {
  return slot.type === item.type && slot.level >= item.level;
}

// Sorted smallest first. In a chain of slot sizes, taking the smallest
// adequate slot always leaves at least as many options for the next item.
function available(slots: Slot[], reserve: Slot[]) {
  const free = slots.slice().sort((a, b) => a.level - b.level);
  for (const item of reserve) {
    const index = free.findIndex(slot => fits(slot, item));
    if (index < 0) return null;
    free.splice(index, 1);
  }
  return free;
}

export function jewelSolver(ids: string[], jewels: Decoration[], reserve: Slot[], inventory: Query["inventory"]) {
  const options = jewels.map(jewel => ({
    jewel,
    points: levels(ids, jewel.skills),
    count: inventory[jewel.id] ?? Infinity,
  })).filter(o => o.count > 0 && o.points.some(Boolean));
  // Equal unrestricted jewels can differ in off-target skills. Keep a real
  // representative, but never merge separate limited stocks.
  const seen = new Set<string>();
  const choices = options.filter(({ jewel, points, count }) => {
    if (count !== Infinity) return true;
    const key = jewel.type + jewel.level + ":" + points;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  const bySkill = ids.map((_, i) => choices.filter(o => o.points[i] > 0)
    .sort((a, b) => b.points[i] - a.points[i] || a.jewel.level - b.jewel.level));
  const single = choices.every(o => o.jewel.skills.length === 1 && o.jewel.skills[0].level === 1)
    && new Set(choices.map(o => o.jewel.type)).size <= 1;

  return (need: number[], slots: Slot[]): Decoration[] | null => {
    const free = available(slots, reserve);
    if (!free) return null;
    const used: Decoration[] = [];
    if (single) {
      for (let i = 0; i < need.length; i++) {
        let left = need[i];
        // Always use the lowest-tier stock for each skill first.
        for (const { jewel, count } of bySkill[i]) {
          const n = Math.min(left, count);
          if (n > free.length) return null;
          for (let j = 0; j < n; j++) {
            const index = free.findIndex(s => fits(s, jewel));
            if (index < 0) return null;
            free.splice(index, 1);
            used.push(jewel);
          }
          left -= n;
          if (left <= 0) break;
        }
        if (left > 0) return null;
      }
      return used;
    }

    function fill(left: number[]): boolean {
      let target = -1;
      for (let i = 0; i < left.length; i++) {
        if (left[i] > 0 && (target < 0 || bySkill[i].length < bySkill[target].length)) target = i;
      }
      if (target < 0) return true;
      if (!free!.length) return false;
      for (const option of bySkill[target]) {
        if (!option.count) continue;
        const index = free!.findIndex(s => fits(s, option.jewel));
        if (index < 0) continue;
        const [slot] = free!.splice(index, 1);
        option.count--;
        const success = fill(left.map((n, i) => n - option.points[i]));
        option.count++;
        if (success) {
          used.push(option.jewel);
          return true;
        }
        free!.splice(index, 0, slot);
      }
      return false;
    }
    return fill(need) ? used : null;
  };
}

export function place(layout: Slot[][], jewels: Decoration[], reserve: Slot[]) {
  const slots = layout.flatMap((list, piece) => list.map((s, slot) => ({ ...s, piece, slot })))
    .sort((a, b) => a.level - b.level);
  const free: Slot[] = [];
  for (const item of reserve) {
    const [reserved] = slots.splice(slots.findIndex(s => fits(s, item)), 1);
    free.push({ type: reserved.type, level: reserved.level });
  }
  const placements: Build["placements"] = jewels.map(jewel => {
    const [{ piece, slot }] = slots.splice(slots.findIndex(s => fits(s, jewel)), 1);
    return { piece, slot, id: jewel.id };
  });
  for (const { type, level } of slots) free.push({ type, level });
  return { placements, free };
}
