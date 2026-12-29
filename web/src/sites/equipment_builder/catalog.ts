import { inject, provide, type InjectionKey } from "vue";
import { messages, useLocale } from "../../i18n";
import type { Data, Grant, Labels, Part, Piece, Slot } from "./types";

export const parts: Part[] = ["HELM", "BODY", "ARM", "WAIST", "LEG"];
export const elements = [
  ["fire", "FIRE"], ["water", "WATER"], ["thunder", "ELEC"], ["ice", "ICE"], ["dragon", "DRAGON"],
] as const;
export const weaponIcons: Record<string, string> = {
  LongSword: "Wp00", ShortSword: "Wp01", TwinSword: "Wp02", Tachi: "Wp03", Hammer: "Wp04",
  Whistle: "Wp05", Lance: "Wp06", Gunlance: "Wp07", SlashAxe: "Wp08", ChargeAxe: "Wp09",
  Rod: "Wp10", Bow: "Wp11", HeavyBowgun: "Wp12", LightBowgun: "Wp13",
};
export const modes = ["all", "owned", "fixed", "none"] as const;
export const engines = ["auto", "cpu", "gpu"] as const;
export const categories = ["WEAPON", "EQUIP", "SERIES", "GROUP"] as const;
export const slotTypes = ["weapon", "armor"] as const;
export const byId = <T extends { id: string }>(items: T[]) => new Map(items.map(item => [item.id, item]));
export const plain = <T>(value: T): T => JSON.parse(JSON.stringify(value));
export const contains = (text: string, input: string) =>
  text.normalize("NFKC").toLocaleLowerCase().includes(input.trim().normalize("NFKC").toLocaleLowerCase());

export function provideCatalog(data: Data, labels: Labels) {
  const locale = useLocale();
  const c = messages(locale).equipment_builder;
  const name = (id: string) => id === "custom" ? c.custom : labels.names[id] ?? id;
  const skills = byId(data.skills);
  const armor = byId(data.armor);
  const charms = byId(data.charms);
  const weapons = byId(data.weapons);
  const decorations = byId(data.decorations);
  const patterns = byId(data.patterns);
  const rares = data.armor.map(a => a.rare);
  const upgrades = data.armor.some(a => a.upgradedDefense != null || a.upgradedSlots != null);
  const level = (id: string, n: number) => {
    const category = skills.get(id)?.category;
    return category === "GROUP" || category === "SERIES" ? n + c.pieces : "Lv." + n;
  };
  const skillText = (grants: Grant[]) => grants.map(g => name(g.id) + " " + level(g.id, g.level)).join(" · ");
  const slotsText = (slots: Slot[]) => slots.map(s => c[s.type] + " " + s.level).join(" · ");
  const charmText = (p: Piece) => charms.has(p.id) ? name(p.id) :
    [name(p.id), skillText(p.skills), slotsText(p.slots)].filter(Boolean).join(" / ");
  const catalog = {
    data, labels, c, locale, name, skills, weapons, armor, charms, decorations, patterns, upgrades,
    minRare: Math.min(...rares), maxRare: Math.max(...rares), level, skillText, slotsText, charmText,
    slotLevels: [...new Set(data.decorations.map(d => d.level))].sort((a, b) => a - b),
  };
  provide(key, catalog);
  return catalog;
}

export type Catalog = ReturnType<typeof provideCatalog>;
const key: InjectionKey<Catalog> = Symbol("equipment");
export const useCatalog = () => inject(key)!;
