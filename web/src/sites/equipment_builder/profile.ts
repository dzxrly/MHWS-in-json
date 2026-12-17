import { engines, modes, parts, plain, slotTypes, type Catalog } from "./catalog";
import { charmKey, validateCharm } from "./solver/amulets";
import type { Build, Grant, Piece, Query, Slot } from "./types";

export { charmKey };
export const defaultLimit = 200;

export interface WeaponChoice {
  type: string;
  id: string;
  custom: Pick<Piece, "skills" | "slots">;
  series: string;
  group: string;
}

export interface Conditions extends Omit<Query, "weapon"> {
  weapon: WeaponChoice;
  mineOnly: boolean;
}
export interface Favorite {
  weapon: WeaponChoice;
  upgrade: boolean;
  targets: Grant[];
  build: Build;
}
export interface Profile {
  gameVersion: string;
  conditions: Conditions;
  favorites: Favorite[];
}

export function initialProfile(cat: Catalog): Profile {
  return {
    gameVersion: cat.data.gameVersion,
    conditions: {
      weapon: {
        type: Object.keys(cat.labels.weaponTypes)[0], id: "custom", series: "", group: "",
        custom: { slots: Array.from({ length: 3 }, () => ({ type: "weapon", level: 3 })), skills: [] },
      },
      targets: [], mode: "all", owned: [], ownedFixed: [], selected: [], inventory: {}, mineOnly: false,
      locks: {}, excluded: [], minRare: cat.minRare, maxRare: cat.maxRare,
      upgrade: false, minDefense: 0, minResistance: Array(5).fill(-999), reserve: [],
      limit: defaultLimit, engine: "auto",
    },
    favorites: [],
  };
}

export function currentWeapon(cat: Catalog, choice: WeaponChoice): Piece {
  if (choice.id === "custom") return { id: choice.id, rare: 0, ...choice.custom };
  const actual = cat.weapons.get(choice.id)!;
  if (!actual.artian) return actual;
  return {
    ...actual,
    skills: [...actual.skills, ...[choice.series, choice.group].filter(Boolean).map(id => ({ id, level: 1 }))],
  };
}

export function makeQuery(cat: Catalog, q: Conditions): Query {
  const { weapon, mineOnly, ...rest } = q;
  return plain({
    ...rest,
    weapon: currentWeapon(cat, weapon),
    inventory: mineOnly
      ? Object.fromEntries(cat.data.decorations.map(d => [d.id, q.inventory[d.id] ?? 0]))
      : q.inventory,
  });
}

export function armorSlots(cat: Catalog, id: string, upgrade: boolean) {
  const piece = cat.armor.get(id)!;
  return upgrade && piece.upgradedSlots ? piece.upgradedSlots : piece.slots;
}

// Validate references against the active game tables before replacing local data.
export function readProfile(cat: Catalog, raw: string): Profile {
  const profile: Profile = JSON.parse(raw);
  const q = profile.conditions;
  const integer = (v: number, min = 0, max = Number.MAX_SAFE_INTEGER) =>
    Number.isSafeInteger(v) && v >= min && v <= max;
  const slots = (list: Slot[]) => Array.isArray(list) && list.every(s =>
    slotTypes.includes(s.type) && cat.slotLevels.includes(s.level));
  const grants = (list: Grant[], targets = false) => Array.isArray(list) &&
    new Set(list.map(g => g.id)).size === list.length && list.every(g => {
      const skill = cat.skills.get(g.id);
      return skill && (targets ? skill.levels.includes(g.level) : integer(g.level, 1));
    });
  const validWeapon = (w: WeaponChoice) => {
    const actual = cat.weapons.get(w.id);
    return Object.hasOwn(cat.labels.weaponTypes, w.type) && (w.id === "custom" || actual?.type === w.type) &&
      slots(w.custom.slots) && w.custom.slots.every(s => s.type === "weapon") &&
      grants(w.custom.skills) && w.custom.skills.every(g => g.level <= Math.max(...cat.skills.get(g.id)!.levels)) &&
      ((!w.series && !w.group) || (actual?.artian && cat.data.artian.some(([s, g]) =>
        (!w.series || w.series === s) && (!w.group || w.group === g))));
  };
  const validRandom = (p: Piece) => cat.patterns.has(p.id) && p.rare === cat.patterns.get(p.id)!.rare &&
    p.defense == null && slots(p.slots) && grants(p.skills) && validateCharm(cat.data, p) === "ok";
  const validUpgrade = (v: boolean) => v === false || (v === true && cat.upgrades);
  const resistances = (list: number[]) => Array.isArray(list) && list.length === 5 && list.every(v => integer(v, -999));
  const validFavorite = ({ weapon, build: b, upgrade, targets }: Favorite) => {
    if (!validWeapon(weapon) || !validUpgrade(upgrade) || !grants(targets, true) ||
      !Array.isArray(b.armor) || b.armor.length !== parts.length ||
      !parts.every((part, i) => cat.armor.get(b.armor[i])?.part === part) ||
      !grants(b.skills) || !slots(b.free) || !integer(b.defense) || !resistances(b.resistance)) return false;
    if (b.source === "none") {
      if (b.charm !== null) return false;
    } else if (!b.charm) return false;
    else if (b.source === "fixed") {
      if (!cat.charms.has(b.charm.id)) return false;
      b.charm = cat.charms.get(b.charm.id)!;
    } else if (!["theory", "owned"].includes(b.source) || !validRandom(b.charm)) return false;
    const layout = [currentWeapon(cat, weapon).slots, ...b.armor.map(id => armorSlots(cat, id, upgrade)), b.charm?.slots];
    const used = new Set<string>();
    return Array.isArray(b.placements) && b.placements.every(p => {
      const key = p.piece + ":" + p.slot;
      const slot = layout[p.piece]?.[p.slot];
      const jewel = cat.decorations.get(p.id);
      if (!integer(p.piece) || !integer(p.slot) || used.has(key) || !jewel || !slot ||
        slot.type !== jewel.type || slot.level < jewel.level) return false;
      used.add(key);
      return true;
    });
  };
  const savedMode: string = q.mode;
  if (savedMode === "locked") q.mode = "owned";
  if (typeof q.selected === "string") q.selected = q.selected ? [q.selected] : [];
  if (!Array.isArray(q.selected) || !Array.isArray(q.owned) || !q.owned.every(validRandom)) {
    throw new Error(cat.c.invalid);
  }
  const legacy = q.ownedFixed === undefined;
  if (legacy) q.ownedFixed = q.selected.filter(id => cat.charms.has(id));
  if (!Array.isArray(q.ownedFixed) || !q.ownedFixed.every(id => cat.charms.has(id))) {
    throw new Error(cat.c.invalid);
  }
  const personal = new Set([...q.owned.map(charmKey), ...q.ownedFixed]);
  if (typeof profile.gameVersion !== "string" || !validWeapon(q.weapon) || !grants(q.targets, true) ||
    !modes.includes(q.mode) || !engines.includes(q.engine) || typeof q.mineOnly !== "boolean" ||
    personal.size !== q.owned.length + q.ownedFixed.length || !validUpgrade(q.upgrade) ||
    !slots(q.reserve) || !resistances(q.minResistance) || !integer(q.minDefense) ||
    !integer(q.minRare, cat.minRare, cat.maxRare) || !integer(q.maxRare, q.minRare, cat.maxRare) ||
    !integer(q.limit, 1, 500) || !Array.isArray(q.excluded) ||
    !q.excluded.every(id => cat.armor.has(id) || cat.charms.has(id)) ||
    new Set(q.selected).size !== q.selected.length ||
    !q.selected.every(key => personal.has(key) && !q.excluded.includes(key)) ||
    !q.locks || typeof q.locks !== "object" || Array.isArray(q.locks) ||
    !Object.entries(q.locks).every(([part, id]) => cat.armor.get(id)?.part === part && !q.excluded.includes(id)) ||
    !q.inventory || typeof q.inventory !== "object" || Array.isArray(q.inventory) ||
    !Object.entries(q.inventory).every(([id, count]) => cat.decorations.has(id) && integer(count)) ||
    !Array.isArray(profile.favorites) || !profile.favorites.every(validFavorite)) {
    throw new Error(cat.c.invalid);
  }
  // Before personal checkboxes, only locked mode restricted the active selection.
  if (legacy && savedMode !== "locked") q.selected = [...personal];
  return profile;
}
