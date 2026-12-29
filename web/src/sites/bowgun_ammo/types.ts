export type Weapon = "heavy" | "light";
export const weaponIcons = { heavy: "Wp12", light: "Wp13" } as const;
export const modes = ["motion", "rapid", "variable", "rapidLast", "kick"] as const;
export type Mode = (typeof modes)[number];

export interface AmmoName {
  id: string;
  name: string;
}

export type AmmoEntry = AmmoName & Pick<Ammo, "group" | "icon">;

export interface AmmoIndex {
  labels: Record<string, string>;
  ammo: AmmoName[];
}

export interface ShotRange {
  start: number;
  end: number;
  limit: number;
  rates: [number, number, number];
  skill: [number, number, number][];
}

export interface Gun {
  motion: number;
  lv: number[];
  range?: ShotRange;
  custom?: number[];
  compress?: number;
  rapid?: number;
  variable?: number;
  rapidLast?: number;
  kick?: number;
  attr?: number;
  rapidAttr?: number;
  variableAttr?: number;
  rapidLastAttr?: number;
  kickAttr?: number;
}

export interface Hit {
  request: number;
  stage: "impact" | "blast" | "child" | "slash" | "charge" | "chargeBlast" | "pierce" | "pellet" | "heal" | "status";
  attack: number;
  fixed: number;
  element?: number;
  elementType?: string;
  elementRate: number;
  fixedStatus?: { type: string; value: number };
  statusRate: number;
  stun: number;
  heavy?: Gun;
  light?: Gun;
  level?: number;
}

export interface Ammo {
  id: string;
  icon: { cell: number; color: string };
  group: "physical" | "element" | "special" | "status" | "support" | "compressed";
  paired?: string;
  levels: number[];
  hits: Hit[];
  lightLevels?: number[];
  rapidLevels?: number[];
}

export interface AmmoData {
  aimRate: number;
  ammo: Ammo[];
}
